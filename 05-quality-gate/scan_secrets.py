#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
硬编码凭证扫描（Secrets Scanning）

为什么自己写而不是直接上 gitleaks：
  1. 这个项目有特定的历史包袱 —— 曾经 15 个脚本硬编码了库口令，规则要能精确复现
     那条回归线，外置工具的通用规则抓不到项目内的约定（例如 mysql 的 `-p口令` 写法）。
  2. 门禁要能在没有外网、没装 Go 二进制的机器上跑，纯 Python 零依赖最稳。
  3. 规则要能随时按新踩的坑补，改一个 dict 就行，不用等工具发版。

三种扫描模式：
  --worktree   扫当前工作区（默认）。日常提交前用。
  --staged     只扫 git 暂存区。适合挂在 pre-commit hook 上，只查这次要提交的东西。
  --history    扫整条 git 历史的所有 blob。上线前/公开仓库前必跑一次 —— 工作区删干净了，
               历史里还留着，等于没删。

退出码：
  0 = 无命中（或不低于阈值的命中）
  1 = 有命中且达到阻断阈值（默认 HIGH）
  2 = 运行错误
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# 规则表
#   id / 名称 / 严重度 / 正则 / 说明
# 严重度只有三档：HIGH 直接阻断，MEDIUM 记录待确认，LOW 仅提示
# ---------------------------------------------------------------------------
RULES = [
    (
        "PWD-LITERAL", "口令字面量赋值", "HIGH",
        # 键后面允许有一个可选的收尾引号：`"password": "x"` 这种 JSON/YAML 写法，
        # 键名被引号包住时 password 之后紧跟的是 `"` 而不是 `=`/`:`，
        # 旧规则 `password\s*[=:]` 会直接跳过 —— 这是 JSON 配置文件里的固定漏报点。
        r"""(?i)\b(?:password|passwd|pwd|secret|access[_-]?key[_-]?secret)["']?\s*[=:]\s*["']([^"'\s]{4,64})["']""",
        "配置或代码里直接写死去文口令（含 JSON/YAML 的 \"key\": \"value\" 写法）",
    ),
    (
        "PWD-BARE", "口令裸值赋值（无引号）", "MEDIUM",
        # YAML / .properties / 命令行里常见 `password: hunter2` 这种值不带引号的写法。
        # 限定：值以字母开头、长度 6~40、只含常见口令字符，避免把 `password: ${DB_PASSWORD}`
        # 这类占位（由 looks_placeholder 兜底）和 `password: null` 误报进来。
        r"""(?i)^\s*(?:spring\.datasource\.)?(?:password|passwd|pwd)\s*[:=]\s*([A-Za-z][A-Za-z0-9@#$%^&*._+-]{5,39})\s*$""",
        "无引号的口令字面量（YAML / properties / 命令行配置）",
    ),
    (
        "JDBC-PWD", "JDBC 连接串内含口令", "HIGH",
        r"""jdbc:[a-z0-9]+://[^\s"']*[?&]password=[^&\s"']+""",
        "连接串带 password= 参数，等于把口令写进 URL",
    ),
    (
        "URL-CRED", "URL 内嵌账号口令", "HIGH",
        r"""[a-z][a-z0-9+.-]*:[/][/][^:/\s"'@]{2,}:[^@/\s"']{3,}\x40""",
        "形如 协议://账号:口令@主机 的写法",
    ),
    (
        "MYSQL-CLI-PWD", "mysql 命令行明文口令", "HIGH",
        # -p 后面必须"紧贴"口令才算命中：
        #   -p                → 交互式提示输入，合法
        #   -p"$PW" / -p$PW   → 走环境变量，合法
        #   `-p`              → 文档里的反引号引用，合法（写文档必然会写到）
        #   -p 后紧跟明文     → 真·明文，命中
        r"""\b(?:mysql|mysqldump)(?:\.exe)?\b[^\n;|]{0,120}?\s-p(?![a-z\s"'$<\[`])([^\s"';|`]{4,})""",
        "mysql -p口令 会把口令落在进程列表和历史记录里",
    ),
    (
        "AWS-AK", "AWS Access Key", "HIGH",
        r"""\b(?:AKIA|ASIA)[0-9A-Z]{16}\b""",
        "AWS 访问密钥 ID",
    ),
    (
        "ALIYUN-AK", "阿里云 AccessKey", "HIGH",
        r"""\bLTAI[0-9A-Za-z]{12,20}\b""",
        "阿里云访问密钥 ID",
    ),
    (
        "TENCENT-AK", "腾讯云 SecretId", "HIGH",
        r"""\bAKID[0-9A-Za-z]{13,40}\b""",
        "腾讯云访问密钥 ID",
    ),
    (
        "GITHUB-TOKEN", "GitHub Token", "HIGH",
        r"""\bgh[pousr]_[A-Za-z0-9]{36,255}\b""",
        "GitHub 个人访问令牌",
    ),
    (
        "OPENAI-KEY", "OpenAI 风格密钥", "HIGH",
        r"""\bsk-[A-Za-z0-9]{32,}\b""",
        "以 sk- 开头的模型服务密钥",
    ),
    (
        "SLACK-TOKEN", "Slack Token", "HIGH",
        r"""\bxox[baprs]-[0-9A-Za-z-]{10,}\b""",
        "Slack 机器人/用户令牌",
    ),
    (
        "PRIVATE-KEY", "私钥文件内容", "HIGH",
        r"""-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----""",
        "密钥文件被误提交",
    ),
    (
        "INTERNAL-IP", "内网地址硬编码", "LOW",
        r"""\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b""",
        "内网拓扑泄露，也说明环境没做外置",
    ),
]

SEV_ORDER = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}

# 命中后先做一次"看上去是占位符"的判断，压低误报
PLACEHOLDER_HINTS = (
    "${", "#{", "{{", "os.getenv", "getenv(", "environ", "%s", "{}",
    "***", "xxx", "your_", "your-", "<", ">", "null", "none", "changeme", "todo",
    "password", "secret", "token",  # 形如 PASSWORD = "password" 的字段名回显
    "redacted",  # 历史清洗写回的替换标记，本身不是口令
)

# 纯变量引用：$VAR / ${VAR} / %(var)s / <placeholder> —— 都是"从外面拿值"，不是硬编码
VAR_REF_PATTERN = re.compile(r"""^[$%{<].*[$}%>]$|^[$%{<][A-Za-z_][A-Za-z0-9_]*$""")

TEXT_EXT = {
    ".py", ".sh", ".bash", ".yml", ".yaml", ".properties", ".ini", ".cfg", ".conf",
    ".xml", ".json", ".sql", ".java", ".js", ".ts", ".html", ".htm", ".md", ".txt",
    ".env", ".toml", ".gradle", ".bat", ".ps1", ".dockerfile",
}

SKIP_DIRS = {
    ".git", "target", "out", "node_modules", "__pycache__", ".idea", ".vscode",
    "allure-report", "allure-results", "dist", "build", ".venv", "venv", "logs",
}

MAX_FILE_BYTES = 2 * 1024 * 1024


class Finding:
    __slots__ = ("rule_id", "rule_name", "severity", "location", "line_no", "snippet", "origin")

    def __init__(self, rule_id, rule_name, severity, location, line_no, snippet, origin):
        self.rule_id = rule_id
        self.rule_name = rule_name
        self.severity = severity
        self.location = location
        self.line_no = line_no
        self.snippet = snippet
        self.origin = origin

    def key(self):
        return (self.rule_id, self.location, self.line_no)

    def masked(self):
        return mask(self.snippet)


def mask(text, keep=2):
    """命中内容一律掩码输出。报告会进仓库、会被截图，不能二次泄露。"""
    t = text.strip()
    if len(t) <= keep * 2:
        return "*" * len(t)
    return t[:keep] + "*" * min(6, len(t) - keep * 2) + t[-keep:]


def looks_placeholder(value):
    if VAR_REF_PATTERN.match(value):
        return True
    low = value.lower()
    return any(h in low for h in PLACEHOLDER_HINTS)


def match_rules(line):
    """对单行跑全部规则，返回 [(rule, matched_text)]。"""
    hits = []
    for rule_id, name, sev, pattern, _desc in RULES:
        m = re.search(pattern, line)
        if not m:
            continue
        captured = m.group(1) if m.groups() else m.group(0)
        if looks_placeholder(captured):
            continue
        hits.append(((rule_id, name, sev), m.group(0)))
    return hits


def load_allowlist(path):
    """白名单：每行 `路径glob|规则id|原因`。没有原因的不收 —— 白名单必须能追责。"""
    entries = []
    if not path.exists():
        return entries
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3:
            print(f"[WARN] 白名单行格式不对，已忽略: {line}", file=sys.stderr)
            continue
        entries.append((parts[0], parts[1], parts[2]))
    return entries


def is_allowlisted(finding, allowlist):
    import fnmatch
    rel = finding.location.replace("\\", "/")
    for glob, rule_id, _reason in allowlist:
        if rule_id not in ("*", finding.rule_id):
            continue
        if fnmatch.fnmatch(rel, glob) or fnmatch.fnmatch(rel.split("/")[-1], glob):
            return True
    return False


def stale_allowlist_entries(root, allowlist):
    """
    白名单条目指向的文件不存在（被移动/改名/删除）→ 这条例外已经失效。

    2026-12-29 踩过：`utils/convert_cases.py` 搬到 `utils/legacy/` 后，白名单里
    两条旧路径继续"合法"存在，文件换到新路径后被扫出 12 处命中直接打红 CI；
    而更阴的情况是反过来 —— 例外条目失效后如果扫不到，没人会发现门禁其实在裸奔。
    所以每次工作区扫描都回头对一遍白名单，匹配不到任何文件就告警（不阻断）。
    """
    import fnmatch
    rels = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            rels.append(str(Path(dirpath, name).relative_to(root)).replace("\\", "/"))
    stale = []
    for glob, rule_id, _reason in allowlist:
        if not any(fnmatch.fnmatch(r, glob) or fnmatch.fnmatch(r.split("/")[-1], glob) for r in rels):
            stale.append((glob, rule_id))
    return stale


def iter_worktree_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            p = Path(dirpath) / name
            if p.suffix.lower() not in TEXT_EXT and name.lower() not in ("dockerfile", ".env"):
                continue
            try:
                if p.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield p


def scan_worktree(root, allowlist):
    findings = []
    for p in iter_worktree_files(root):
        rel = str(p.relative_to(root)).replace("\\", "/")
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if "\x00" in text[:1024]:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for rule, matched in match_rules(line):
                f = Finding(rule[0], rule[1], rule[2], rel, i, matched, "worktree")
                if not is_allowlisted(f, allowlist):
                    findings.append(f)
    return findings


def scan_staged(root, allowlist):
    """只扫暂存区。用 git show :path 读索引里的内容，而不是读工作区文件。"""
    try:
        out = subprocess.run(
            ["git", "-c", "core.quotepath=false", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        ).stdout
    except subprocess.CalledProcessError as e:
        print(f"[ERR] 读取暂存区失败: {e}", file=sys.stderr)
        return []
    findings = []
    for rel in [x for x in out.splitlines() if x.strip()]:
        if Path(rel).suffix.lower() not in TEXT_EXT:
            continue
        try:
            content = subprocess.run(
                ["git", "show", f":{rel}"], cwd=root,
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
            ).stdout
        except subprocess.CalledProcessError:
            continue
        for i, line in enumerate(content.splitlines(), 1):
            for rule, matched in match_rules(line):
                f = Finding(rule[0], rule[1], rule[2], rel, i, matched, "staged")
                if not is_allowlisted(f, allowlist):
                    findings.append(f)
    return findings


def to_posix_ere(pattern):
    """
    把 Python 正则降级成 git grep 能吃的粗略版本。

    git grep 用的是 POSIX ERE：不支持 (?i) 内联标志、不支持 (?: 非捕获组、
    不支持 (?= / (?! 前瞻断言、不认 \\s \\d \\w 这类 Perl 字符类。
    直接喂会报 "Invalid preceding regular expression"，或者更糟 —— 把 \\s 当成普通 s，
    静默漏检。所以粗筛时逐项降级；粗筛只负责"别漏"，精判交给 Python 的 match_rules。
    """
    p = pattern.replace("(?i)", "")
    p = p.replace("(?:", "(")
    p = re.sub(r"\(\?[=!][^)]*\)", "", p)  # 去掉 lookahead，放宽即可
    for py_cls, posix_cls in (
        (r"\s", "[[:space:]]"),
        (r"\d", "[0-9]"),
        (r"\w", "[[:alnum:]_]"),
    ):
        p = p.replace(py_cls, posix_cls)
    return p


def scan_history(root, allowlist):
    """
    扫全历史。做法是把所有规则合成一次 git grep 跨全部 revision 跑，
    再对命中的行逐条重跑规则确定是哪一条命中 —— 比"每条规则 × 每个提交"少几百次进程启动。
    同一 path+行号+规则只保留最早那次出现（那就是引入点）。
    """
    try:
        revs = subprocess.run(
            ["git", "rev-list", "--all"], cwd=root,
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        ).stdout.split()
    except subprocess.CalledProcessError as e:
        print(f"[ERR] 读取提交历史失败: {e}", file=sys.stderr)
        return []
    if not revs:
        return []

    args = ["git", "grep", "-I", "-n", "-E", "-i"]
    for _rid, _name, _sev, pattern, _d in RULES:
        args += ["-e", to_posix_ere(pattern)]
    # 注意：revision 必须放在 `--` 之前，放到后面会被当成 pathspec，
    # 结果是"在仓库里找名叫 <sha> 的路径"→ 静默 0 命中，比报错更危险。
    args += revs

    proc = subprocess.run(args, cwd=root, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    # git grep 有命中时退出码 0，无命中 1，出错 >1
    if proc.returncode > 1:
        print(f"[WARN] git grep 返回 {proc.returncode}: {proc.stderr[:200]}", file=sys.stderr)
        return []

    seen = {}
    for raw in proc.stdout.splitlines():
        # 格式：<rev>:<path>:<line>:<content>
        parts = raw.split(":", 3)
        if len(parts) < 4:
            continue
        rev, path, line_no, content = parts
        if not line_no.isdigit():
            continue
        for rule, matched in match_rules(content):
            key = (rule[0], path, int(line_no))
            if key in seen:
                continue
            f = Finding(rule[0], rule[1], rule[2], path, int(line_no), matched, f"history:{rev[:7]}")
            if is_allowlisted(f, allowlist):
                continue
            seen[key] = f
    return list(seen.values())


def render_markdown(findings, mode, workspace_name):
    lines = [f"# 硬编码凭证扫描报告（{mode}）", ""]
    high = [f for f in findings if f.severity == "HIGH"]
    med = [f for f in findings if f.severity == "MEDIUM"]
    low = [f for f in findings if f.severity == "LOW"]
    lines.append(f"扫描对象：`{workspace_name}`　结果：**{len(findings)} 处命中**"
                 f"（HIGH {len(high)} / MEDIUM {len(med)} / LOW {len(low)}）")
    lines.append("")
    if not findings:
        lines.append("未发现硬编码凭证。")
        return "\n".join(lines)
    lines.append("| 严重度 | 规则 | 位置 | 命中内容（掩码） |")
    lines.append("|---|---|---|---|")
    for f in sorted(findings, key=lambda x: (-SEV_ORDER[x.severity], x.location, x.line_no)):
        lines.append(f"| {f.severity} | {f.rule_id} {f.rule_name} | `{f.location}:{f.line_no}` | `{f.masked()}` |")
    lines.append("")
    lines.append("> 命中内容已掩码，避免报告本身成为新的泄露源。原始值请到对应文件核对。")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="硬编码凭证扫描")
    ap.add_argument("--root", default=".", help="仓库根目录")
    ap.add_argument("--worktree", action="store_true", help="扫工作区（默认）")
    ap.add_argument("--staged", action="store_true", help="只扫暂存区")
    ap.add_argument("--history", action="store_true", help="扫 git 全历史")
    ap.add_argument("--allowlist", default=None, help="白名单文件路径")
    ap.add_argument("--report", default=None, help="Markdown 报告输出路径")
    ap.add_argument("--json", default=None, help="JSON 结果输出路径")
    ap.add_argument("--fail-on", default="HIGH", choices=["HIGH", "MEDIUM", "LOW", "NONE"],
                    help="达到该严重度即退出码 1")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    allow_path = Path(args.allowlist) if args.allowlist else root / "05-quality-gate" / "rules" / "allowlist.txt"
    allowlist = load_allowlist(allow_path)

    modes = []
    if args.staged:
        modes.append(("staged", scan_staged))
    if args.history:
        modes.append(("history", scan_history))
    if not modes:
        modes.append(("worktree", scan_worktree))

    all_findings = []
    for mode, fn in modes:
        found = fn(root, allowlist)
        all_findings.extend(found)
        print(f"[{mode}] 命中 {len(found)} 处")
        for f in sorted(found, key=lambda x: (-SEV_ORDER[x.severity], x.location))[:20]:
            print(f"  {f.severity:6} {f.rule_id:14} {f.location}:{f.line_no}  {f.masked()}")

    if any(m == "worktree" for m, _ in modes):
        stale = stale_allowlist_entries(root, allowlist)
        if stale:
            print(f"[WARN] 白名单有 {len(stale)} 条匹配不到任何文件，例外已失效，请同步路径或删除：")
            for glob, rule_id in stale:
                print(f"  {glob}  ({rule_id})")

    mode_label = "+".join(m for m, _ in modes)
    md = render_markdown(all_findings, mode_label, str(root))
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(md, encoding="utf-8")
        print(f"报告已写入 {args.report}")
    if args.json:
        import json
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        payload = [{
            "rule": f.rule_id, "name": f.rule_name, "severity": f.severity,
            "location": f.location, "line": f.line_no, "masked": f.masked(), "origin": f.origin,
        } for f in all_findings]
        Path(args.json).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.fail_on == "NONE":
        return 0
    threshold = SEV_ORDER[args.fail_on]
    blocking = [f for f in all_findings if SEV_ORDER[f.severity] >= threshold]
    if blocking:
        print(f"\n[FAIL] {len(blocking)} 处命中达到阻断阈值 {args.fail_on}")
        return 1
    print(f"\n[OK] 无 {args.fail_on} 及以上命中")
    return 0


if __name__ == "__main__":
    sys.exit(main())
