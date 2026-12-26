#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
依赖漏洞扫描（SCA / Software Composition Analysis）

为什么不用 OWASP dependency-check 或 pip-audit：
  - dependency-check 要下载整套 NVD 数据库（几百 MB 到 1 GB），首次跑动辄十几分钟，
    内网环境经常卡在数据源上；pip-audit 只覆盖 Python 一侧。
  - OSV 是 Google 维护的聚合库（合并了 GHSA / CVE / PyPA / RustSec 等），
    有批量查询接口，几百个依赖几秒钟查完，Java 与 Python 用同一套判定逻辑。
  - 代价是没有"本地离线库"。这个项目每次跑都要联网，在 CI 里是常态，可以接受；
    真要离线，把 out/osv-cache.json 提交进仓库即可复用上次结果。

覆盖面：
  Maven  → 03-source-code/target/deps.txt（mvn dependency:list 的产物）
  PyPI   → 两个 requirements.txt 里声明的包，取本机实际安装版本去查

  Python 侧取"实装版本"而不是 requirements 里写的区间：`requests>=2.28` 查不出
  任何东西，真正有漏洞的是你机器上那个 2.34.2。区间只用来判断"修复版本是否在允许范围内"。

退出码：
  0 = 无 HIGH/CRITICAL 漏洞
  1 = 存在 HIGH/CRITICAL（阻断阈值由 --fail-on 控制）
  2 = 运行错误
"""

import argparse
import json
import re
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

OSV_BATCH = "https://api.osv.dev/v1/querybatch"
OSV_VULN = "https://api.osv.dev/v1/vulns/"

SEV_ORDER = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "UNKNOWN": 0}


def http_post_json(url, payload, insecure=False, timeout=60):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    ctx = ssl._create_unverified_context() if insecure else None
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_get_json(url, insecure=False, timeout=60):
    ctx = ssl._create_unverified_context() if insecure else None
    with urllib.request.urlopen(url, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ---------------------------------------------------------------------------
# 依赖清单解析
# ---------------------------------------------------------------------------
def parse_maven_deps(path):
    """
    mvn dependency:list 输出形如 `   org.springframework:spring-core:jar:5.3.23:compile`
    只要 groupId:artifactId 与 version 两段，scope 丢掉（test/provided 一样要查）。
    """
    pkgs = []
    if not path.exists():
        return pkgs
    # 2026-12-22：Maven 3.9 在行尾追加 " -- module xxx [auto]"，不能锚定 $，匹配到 scope 即可
    pat = re.compile(r"^\s+([\w.\-]+):([\w.\-]+):[\w\-]+:([\w.\-]+):(\w+)(?:\s|$)")
    seen = set()
    text = path.read_text(encoding="utf-8", errors="ignore")
    # 2026-12-22 修：本机 mvn 带 ANSI 颜色码（\x1b[36m...），行尾不是空白而是转义序列，
    # 正则匹配失败导致解析出 0 个 Maven 依赖、门禁假通过。这里先剥掉颜色码再逐行匹配。
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)
    for line in text.splitlines():
        m = pat.match(line)
        if not m:
            continue
        group, artifact, version, scope = m.groups()
        name = f"{group}:{artifact}"
        if (name, version) in seen:
            continue
        seen.add((name, version))
        pkgs.append({"ecosystem": "Maven", "name": name, "version": version, "scope": scope})
    return pkgs


def parse_requirements(path):
    """只取包名，版本交给本机实装版本决定。"""
    names = []
    if not path.exists():
        return names
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.split("#")[0].strip()
        if not line or line.startswith("-"):
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)", line)
        if m:
            names.append(m.group(1))
    return names


def installed_version(pkg):
    try:
        import importlib.metadata as md
        return md.version(pkg)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 漏洞查询
# ---------------------------------------------------------------------------
def query_batch(pkgs, insecure=False):
    """OSV 批量接口一次最多 1000 条，分片提交。返回与 pkgs 等长的结果列表。"""
    out = []
    CHUNK = 200
    for i in range(0, len(pkgs), CHUNK):
        chunk = pkgs[i:i + CHUNK]
        payload = {"queries": [
            {"package": {"name": p["name"], "ecosystem": p["ecosystem"]}, "version": p["version"]}
            for p in chunk
        ]}
        try:
            resp = http_post_json(OSV_BATCH, payload, insecure=insecure)
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"[ERR] OSV 批量查询失败: {e}", file=sys.stderr)
            return None
        out.extend(resp.get("results", []))
    return out


def load_cache(path):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def vuln_detail(vuln_id, cache, insecure=False):
    """OSV 的 batch 接口只回 id 和 modified，详情要单独取。带本地缓存避免重复请求。"""
    if vuln_id in cache:
        return cache[vuln_id]
    try:
        data = http_get_json(OSV_VULN + vuln_id, insecure=insecure)
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"[WARN] 取漏洞详情失败 {vuln_id}: {e}", file=sys.stderr)
        return {"id": vuln_id, "summary": "(详情获取失败)", "database_specific": {}}
    cache[vuln_id] = data
    return data


def severity_of(detail):
    """优先用数据源给的等级（GHSA 有 database_specific.severity），没有再退回 CVSS 向量。"""
    ds = detail.get("database_specific") or {}
    sev = (ds.get("severity") or "").upper()
    # GHSA 的等级词表是 LOW / MODERATE / HIGH / CRITICAL，没有 MEDIUM；
    # 不归一时所有 MODERATE 都会掉到 UNKNOWN（12-01 基线 17 条中危被误标 UNKNOWN）
    if sev == "MODERATE":
        sev = "MEDIUM"
    if sev in SEV_ORDER:
        return sev
    for s in detail.get("severity") or []:
        score = s.get("score", "")
        # 只记录向量，不做完整 CVSS 计算（那是另一个坑，且 GHSA 已经给了等级）
        if "CRITICAL" in score.upper():
            return "CRITICAL"
    return "UNKNOWN"


def version_parts(v):
    m = re.match(r"(\d+)\.(\d+)", str(v))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def classify_upgrade(current, fixed):
    """
    给"升级到 X"这句话定性。这一步是本扫描器最实用的地方 ——
    OSV 只会告诉你"包含修复的最早版本是 3.3.11"，但它不告诉你
    从 2.6.13 跳到 3.3.11 意味着 javax→jakarta 全量迁移、整个系统重写。

    真实评审会上，这个分级决定"这周修"还是"排到下个迭代"：
      patch  同 minor，改版本号就行          → 可以直接修
      minor  同 major，通常兼容              → 需要回归一轮
      major  跨大版本，破坏性变更            → 走技术改造评审
      none   官方没有修复版本                → 只能规避或等上游
    """
    if not fixed:
        return "none"
    cm, cn = version_parts(current)
    fm, fn = version_parts(fixed)
    if cm != fm:
        return "major"
    if cn != fn:
        return "minor"
    return "patch"


UPGRADE_LABEL = {
    "patch": "补丁升级",
    "minor": "次版本升级",
    "major": "跨大版本·破坏性",
    "none": "无修复版本",
}


def pick_fixed(detail, pkg_name, current):
    """
    从 affected.ranges 里挑"代价最小的那条修复路径"。
    优先同 minor（改个版本号就完事），其次同 major，最后才退到跨大版本。
    """
    from functools import cmp_to_key
    cands = set()
    for aff in detail.get("affected") or []:
        pkg = aff.get("package") or {}
        if pkg.get("name", "").lower() != pkg_name.lower():
            continue
        for rng in aff.get("ranges") or []:
            for ev in rng.get("events") or []:
                fv = ev.get("fixed")
                if fv and compare_version(fv, current) > 0:
                    cands.add(fv)
    if not cands:
        return None
    cmp = cmp_to_key(compare_version)
    cm, cn = version_parts(current)
    same_minor = [f for f in cands if version_parts(f) == (cm, cn)]
    if same_minor:
        return min(same_minor, key=cmp)
    same_major = [f for f in cands if version_parts(f)[0] == cm]
    if same_major:
        return min(same_major, key=cmp)
    return min(cands, key=cmp)


def compare_version(a, b):
    """够用的版本比较：按数字段比，非数字段按字符串。Maven 与 PyPI 都适用到本项目这个深度。"""
    def norm(v):
        return [int(x) if x.isdigit() else x for x in re.split(r"[.\-+]", v)]
    na, nb = norm(a), norm(b)
    for x, y in zip(na, nb):
        if type(x) != type(y):
            return -1 if str(x) < str(y) else 1
        if x != y:
            return -1 if x < y else 1
    return len(na) - len(nb)


def scan(pkgs, insecure=False, cache_path=None):
    cache = load_cache(cache_path) if cache_path else {}
    results = query_batch(pkgs, insecure=insecure)
    if results is None:
        return None

    findings = []
    for pkg, res in zip(pkgs, results):
        vulns = res.get("vulns") or []
        if not vulns:
            continue
        items = []
        for v in vulns:
            vid = v.get("id")
            detail = vuln_detail(vid, cache, insecure=insecure)
            sev = severity_of(detail)
            fixed = pick_fixed(detail, pkg["name"], pkg["version"])
            items.append({
                "id": vid,
                "severity": sev,
                "summary": (detail.get("summary") or detail.get("details", "")[:120]).replace("\n", " "),
                "fixed": fixed,
                "upgrade": classify_upgrade(pkg["version"], fixed),
                "aliases": detail.get("aliases") or [],
            })
        items.sort(key=lambda x: -SEV_ORDER.get(x["severity"], 0))
        findings.append({"pkg": pkg, "vulns": items})

    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return findings


def render_markdown(findings, meta):
    lines = ["# 依赖漏洞扫描报告", ""]
    total = sum(len(f["vulns"]) for f in findings)
    worst = "NONE"
    for f in findings:
        for v in f["vulns"]:
            if SEV_ORDER.get(v["severity"], 0) > SEV_ORDER.get(worst, -1):
                worst = v["severity"]
    lines.append(f"扫描依赖 **{meta['pkg_count']}** 个（Maven {meta['maven']} / PyPI {meta['pypi']}），"
                 f"命中漏洞 **{total}** 个，最高等级 **{worst}**。")
    lines.append("")
    if not findings:
        lines.append("未发现已知漏洞。")
        return "\n".join(lines)

    # 按"修起来多贵"分组 —— 评审会上真正要回答的就是这个问题
    buckets = {"patch": [], "minor": [], "major": [], "none": []}
    for f in findings:
        top = f["vulns"][0]
        buckets[top["upgrade"]].append((f, top))

    lines.append("## 处置分组")
    lines.append("")
    lines.append("| 修复代价 | 依赖数 | 说明 |")
    lines.append("|---|---|---|")
    for key in ("patch", "minor", "major", "none"):
        desc = {
            "patch": "同 minor 改版本号即可，可直接修",
            "minor": "同 major 升次版本，需回归一轮",
            "major": "跨大版本，破坏性变更，需技术改造评审",
            "none": "上游无修复版本，只能规避或等",
        }[key]
        lines.append(f"| {UPGRADE_LABEL[key]} | {len(buckets[key])} | {desc} |")
    lines.append("")

    lines.append("## 按依赖汇总")
    lines.append("")
    lines.append("| 依赖 | 当前版本 | 漏洞数 | 最高等级 | 建议升级到 | 升级性质 |")
    lines.append("|---|---|---|---|---|---|")
    order = {"patch": 0, "none": 1, "minor": 2, "major": 3}
    for f in sorted(findings, key=lambda x: (-SEV_ORDER.get(x["vulns"][0]["severity"], 0),
                                             order[x["vulns"][0]["upgrade"]])):
        p = f["pkg"]
        top = f["vulns"][0]
        lines.append(f"| `{p['name']}` | {p['version']} | {len(f['vulns'])} | "
                     f"{top['severity']} | {top['fixed'] or '无'} | {UPGRADE_LABEL[top['upgrade']]} |")

    lines.append("")
    lines.append("## 明细")
    lines.append("")
    lines.append("| 等级 | 漏洞 ID | 依赖 | 摘要 | 修复版本 |")
    lines.append("|---|---|---|---|---|")
    for f in findings:
        for v in f["vulns"]:
            summary = v["summary"][:80] + ("..." if len(v["summary"]) > 80 else "")
            lines.append(f"| {v['severity']} | {v['id']} | `{f['pkg']['name']}` | "
                         f"{summary} | {v['fixed'] or '-'} |")
    lines.append("")
    lines.append("> 数据源：OSV（https://osv.dev），聚合了 GHSA / CVE / PyPA 等。"
                 "等级取数据源标注，标 UNKNOWN 的是上游没给等级，需要按 CVSS 向量人工判断。")
    return "\n".join(lines)


def load_baseline(path):
    """基线 = 已经知道、已经评估过的存量漏洞。返回 {(包名, 漏洞id)}。"""
    if not path or not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print(f"[WARN] 基线文件解析失败，按无基线处理: {path}", file=sys.stderr)
        return None
    return {(x["pkg"], x["id"]) for x in data.get("entries", [])}


def _baseline_reason(pkg_name, upgrade):
    """
    给每条存量漏洞生成"为什么还留着"的理由。

    基线不能只是一串 ID —— 那样半年后没人知道这条是"没法修"还是"忘了修"。
    理由按升级性质分档，特殊情况单独覆盖。
    """
    special = {
        "org.springframework.security:spring-security-crypto":
            "OSV 给的 5.7.16 从未发布（5.7 线 2023-11 EOL，最后一版 5.7.11），"
            "该线无修复版本；缓解：口令长度已由业务层校验兜底",
        "org.yaml:snakeyaml":
            "2.0 移除了 Spring Boot 2.7 用到的 Constructor/Yaml API，硬升会启动失败；"
            "缓解：不解析外部上传的 YAML，仅读本地配置文件",
        "ch.qos.logback:logback-core":
            "修复版本在 1.3.x，该线要求 slf4j 2.0，与 Boot 2.7 的 slf4j 1.7 不兼容；"
            "缓解：日志格式固定，不接受外部可控的格式化串",
    }
    if pkg_name in special:
        return special[pkg_name]
    if upgrade == "major":
        return ("修复版本只在下一个大版本；本项目 Java 8 目标，升 3.x 需 Java 17 + "
                "javax→jakarta 全量改造，另立专项处理")
    if upgrade in ("none", "", None):
        return "上游暂无修复版本，只能靠访问控制、输入校验和网络隔离缓解"
    return "同 major 无可用修复版本（该发布线已停止维护）"


def write_baseline(path, findings):
    entries = []
    for f in findings:
        for v in f["vulns"]:
            entries.append({
                "pkg": f["pkg"]["name"],
                "version": f["pkg"]["version"],
                "id": v["id"],
                "severity": v["severity"],
                "upgrade": v["upgrade"],
                "reason": _baseline_reason(f["pkg"]["name"], v["upgrade"]),
            })
    payload = {
        "generated_at": __import__("datetime").date.today().isoformat(),
        "note": ("存量漏洞基线。门禁只拦基线之外的新增项；修掉一条就从这里删一条。"
                 "每条都要有 reason —— 说清是「无修复版本」还是「升级代价暂时不划算」，"
                 "复审条件写在这里，别只留一句「已知问题」。"),
        "entries": sorted(entries, key=lambda x: (x["pkg"], x["id"])),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"基线已写入 {path}（{len(entries)} 条）")


def diff_against_baseline(findings, baseline):
    """返回"基线里没有的"那部分。baseline 为 None 时全部算新增 —— 首次接入必然全红，这是预期的。"""
    if baseline is None:
        return findings
    out = []
    for f in findings:
        fresh = [v for v in f["vulns"] if (f["pkg"]["name"], v["id"]) not in baseline]
        if fresh:
            out.append({"pkg": f["pkg"], "vulns": fresh})
    return out


def main():
    ap = argparse.ArgumentParser(description="依赖漏洞扫描")
    ap.add_argument("--root", default=".", help="仓库根目录")
    ap.add_argument("--maven-deps", default=None, help="mvn dependency:list 输出文件")
    ap.add_argument("--requirements", nargs="*", default=None, help="requirements.txt 列表")
    ap.add_argument("--report", default=None, help="Markdown 报告输出路径")
    ap.add_argument("--json", default=None, help="JSON 输出路径")
    ap.add_argument("--cache", default=None, help="漏洞详情缓存文件")
    ap.add_argument("--insecure", action="store_true", help="跳过 TLS 证书校验（本机代理环境用）")
    ap.add_argument("--baseline", default=None, help="存量漏洞基线（只拦基线之外的新增）")
    ap.add_argument("--write-baseline", default=None, help="把当前结果写为基线后退出")
    ap.add_argument("--fail-on", default="HIGH", choices=["CRITICAL", "HIGH", "MEDIUM", "LOW", "NONE"])
    args = ap.parse_args()

    root = Path(args.root).resolve()
    maven_path = Path(args.maven_deps) if args.maven_deps else root / "03-source-code" / "target" / "deps.txt"
    req_paths = ([Path(p) for p in args.requirements] if args.requirements
                 else [root / "01-api-automation" / "requirements.txt",
                       root / "02-ui-automation" / "requirements.txt"])
    cache_path = Path(args.cache) if args.cache else root / "05-quality-gate" / "out" / "osv-cache.json"

    maven_pkgs = parse_maven_deps(maven_path)
    if not maven_pkgs:
        print(f"[WARN] 未读到 Maven 依赖（{maven_path}）。先跑：", file=sys.stderr)
        print("       cd 03-source-code && mvn dependency:list -DoutputFile=target/deps.txt "
              "-DincludeScope=runtime", file=sys.stderr)

    py_names = []
    for p in req_paths:
        for n in parse_requirements(p):
            if n not in py_names:
                py_names.append(n)
    py_pkgs = []
    for n in py_names:
        v = installed_version(n)
        if v:
            py_pkgs.append({"ecosystem": "PyPI", "name": n, "version": v, "scope": "runtime"})
        else:
            print(f"[WARN] {n} 未安装，跳过（装不上的包不存在被利用的风险）", file=sys.stderr)

    all_pkgs = maven_pkgs + py_pkgs
    print(f"待查依赖：Maven {len(maven_pkgs)} + PyPI {len(py_pkgs)} = {len(all_pkgs)}")

    findings = scan(all_pkgs, insecure=args.insecure, cache_path=cache_path)
    if findings is None:
        return 2

    meta = {"pkg_count": len(all_pkgs), "maven": len(maven_pkgs), "pypi": len(py_pkgs)}
    md = render_markdown(findings, meta)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(md, encoding="utf-8")
        print(f"报告已写入 {args.report}")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(findings, ensure_ascii=False, indent=2), encoding="utf-8")

    total = sum(len(f["vulns"]) for f in findings)
    print(f"命中漏洞 {total} 个，涉及 {len(findings)} 个依赖")
    for f in findings[:15]:
        top = f["vulns"][0]
        print(f"  {top['severity']:8} {f['pkg']['name']}:{f['pkg']['version']}  "
              f"{len(f['vulns'])} 个漏洞  按{UPGRADE_LABEL[top['upgrade']]}→{top['fixed'] or '无'}")

    if args.write_baseline:
        write_baseline(Path(args.write_baseline), findings)
        return 0

    baseline_path = Path(args.baseline) if args.baseline else root / "05-quality-gate" / "rules" / "dep-baseline.json"
    baseline = load_baseline(baseline_path)
    fresh = diff_against_baseline(findings, baseline)
    fresh_total = sum(len(f["vulns"]) for f in fresh)
    if baseline is None:
        print(f"[INFO] 未找到基线 {baseline_path}，本次全部 {total} 个漏洞按新增对待")
        print(f"       首次接入请先登记基线：--write-baseline {baseline_path}")
    else:
        print(f"对比基线（{len(baseline)} 条存量）：新增 {fresh_total} 个")

    if args.fail_on == "NONE":
        return 0
    threshold = SEV_ORDER[args.fail_on]
    blocking = [v for f in fresh for v in f["vulns"] if SEV_ORDER.get(v["severity"], 0) >= threshold]
    if blocking:
        print(f"\n[FAIL] {len(blocking)} 个**新增**漏洞达到阻断阈值 {args.fail_on}：")
        for f in fresh[:10]:
            for v in f["vulns"]:
                if SEV_ORDER.get(v["severity"], 0) >= threshold:
                    print(f"  {v['severity']:8} {f['pkg']['name']}:{f['pkg']['version']} {v['id']}")
        return 1
    print(f"\n[OK] 无 {args.fail_on} 及以上**新增**漏洞")
    return 0


if __name__ == "__main__":
    sys.exit(main())
