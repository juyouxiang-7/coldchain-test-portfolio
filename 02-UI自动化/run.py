#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""UI 自动化统一入口。

解释器固定用 D:\\python\\python.exe（本机唯一装齐依赖的那个），缺包直接报，不自动切换。
只调用 pytest，不改动用例文件。

常用：
    python run.py                    跑全量 118 条
    python run.py --check            只体检
    python run.py --report           跑全量并生成全套报告
    python run.py --case test_02     只跑名称匹配的用例（pytest -k）
    python run.py --fail-fast        首个失败即停
    python run.py --headless         无头模式（不开窗口，适合后台跑）

一气呵成（跑完顺手清库）：
    python run.py --report --cleanup            跑全量 -> 出报告 -> 清理造数（删前自动备份 JSON）
    python run.py --cleanup-dry                 只预览会清哪些行，不删
    python run.py --cleanup                     只清理，不跑用例

报告产物（--report，默认落在 report/）：
    report/allure-results/           allure 原始结果
    report/allure-report/index.html  allure 离线报告（双击即开，不用起服务）
    report/ui_all.xml                junit XML
    report/summary.json              机器可读汇总
    report/UI自动化执行报告_<时间>.md  Markdown 报告

退出码：0 全通过；1 有失败；2 环境不满足。
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

REQUIRED = ["pytest", "selenium", "allure"]
PY_HINT = r"D:\python\python.exe"
ALLURE_BATS = [r"D:\allure\bin\allure.bat", r"C:\allure\bin\allure.bat"]

# 清理脚本复用公开版那份（同 01-接口自动化 的 --cleanup），不在本目录再抄一遍
CLEANUP_CANDIDATES = [
    os.path.join(ROOT, "..", "04-公开版", "_自动化", "05-回归复验", "cleanup_test_data.py"),
    os.path.join(ROOT, "..", "05-脚本备份", "scripts", "cleanup_test_data.py"),
]


def _out(msg=""):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(msg, flush=True)


def _rule(title=""):
    _out("-" * 64 + (("\n" + title) if title else ""))


def check_runtime():
    import importlib.util
    bad = [m for m in REQUIRED if importlib.util.find_spec(m) is None]
    if not bad:
        return
    _out("[FAIL] 当前解释器缺依赖: %s" % ", ".join(bad))
    _out("       当前解释器: %s" % sys.executable)
    _out("       用这一个跑: %s" % PY_HINT)
    sys.exit(2)


def http_ping(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


def collect_count():
    import re
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"],
                       cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    txt = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"(\d+)\s+tests?\s+collected", txt)
    return int(m.group(1)) if m else None


def preflight(base_url):
    ok = True
    _rule("1. 应用可达")
    st = http_ping(base_url)
    if st == 200:
        _out("[ OK ] %s -> 200" % base_url)
    else:
        _out("[FAIL] %s -> %s（应用没起？）" % (base_url, st))
        ok = False

    _rule("2. 用例收集")
    n = collect_count()
    if n:
        _out("[ OK ] 收集到 %d 条用例" % n)
    else:
        _out("[FAIL] 一条都没收集到，检查 pytest.ini 的 testpaths")
        ok = False

    _rule("3. 浏览器")
    try:
        import selenium
        import config
        _out("[ OK ] selenium %s，模式=%s"
             % (getattr(selenium, "__version__", "?"),
                "headless" if config.HEADLESS else "有界面"))
    except Exception as e:
        _out("[WARN] 读取 selenium/config 失败: %s" % str(e)[:80])

    _rule()
    _out("体检结论：%s" % ("通过，可以跑" if ok else "未通过"))
    return ok


def _parse_junit(path):
    import xml.etree.ElementTree as ET
    out = {"total": 0, "passed": 0, "failed": 0, "skipped": 0, "errors": 0,
           "duration": 0.0, "cases": []}
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return out
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    if suite is None:
        return out
    out["total"] = int(suite.get("tests", 0))
    out["failed"] = int(suite.get("failures", 0))
    out["errors"] = int(suite.get("errors", 0))
    out["skipped"] = int(suite.get("skipped", 0))
    out["duration"] = float(suite.get("time", 0) or 0)
    out["passed"] = out["total"] - out["failed"] - out["errors"] - out["skipped"]
    for tc in suite.iter("testcase"):
        # 不能用 `tc.find("failure") or tc.find("error")`：<failure> 只有文本没有子元素，
        # len()==0 使 Element 布尔值为 False，or 会短路成 None，失败用例被误记成 passed。
        node = tc.find("failure")
        if node is None:
            node = tc.find("error")
        status = "passed"
        if node is not None:
            status = "failed" if tc.find("failure") is not None else "error"
        elif tc.find("skipped") is not None:
            status = "skipped"
        msg = ""
        if node is not None:
            raw = (node.get("message") or node.text or "").strip()
            msg = raw.splitlines()[0][:300] if raw else ""
        out["cases"].append({"name": tc.get("name"), "classname": tc.get("classname"),
                             "status": status, "message": msg, "time": tc.get("time")})
    return out


def _allure_exe():
    import shutil
    exe = shutil.which("allure")
    if exe:
        return exe
    for p in ALLURE_BATS:
        if os.path.exists(p):
            return p
    return None


def _cmd_version(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                           encoding="utf-8", errors="replace")
        txt = ((r.stdout or "") + (r.stderr or "")).strip()
        return txt.splitlines()[-1][:40] if txt else "?"
    except Exception:
        return "?"


def _allure_generate(results_dir, report_dir):
    if not os.path.isdir(results_dir) or not os.listdir(results_dir):
        _out("[WARN] allure-results 为空，跳过 HTML 生成")
        return None
    exe = _allure_exe()
    if not exe:
        _out("[WARN] 找不到 allure 命令行，HTML 未生成；allure-results 已保留")
        return None
    cmd = [exe, "generate", results_dir, "-o", report_dir, "--clean"]
    if exe.lower().endswith((".bat", ".cmd")):
        cmd = ["cmd", "/c"] + cmd
    _out("生成 allure 离线报告: %s" % report_dir)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        _out("[WARN] allure generate 失败: %s" % (r.stderr or r.stdout or "")[:200])
        return None
    _out("离线报告入口: %s" % os.path.join(report_dir, "index.html"))
    return report_dir


def _db_env():
    """清理脚本从环境变量读库配置。

    本机若没设 DB_PASSWORD，就沿用 UI 用例自己的连接参数（script/h5_helper.py 的 DB_CFG），
    避免为了清理再让人配一遍环境变量；环境变量始终优先。
    """
    env = os.environ.copy()
    for k, v in (("DB_HOST", "127.0.0.1"), ("DB_PORT", "3306"),
                 ("DB_USER", "root"), ("DB_NAME", "transport_db")):
        env.setdefault(k, v)
    if not env.get("DB_PASSWORD"):
        try:
            p = os.path.join(ROOT, "script")
            if p not in sys.path:
                sys.path.insert(0, p)
            import h5_helper
            pw = (getattr(h5_helper, "DB_CFG", {}) or {}).get("password") or ""
            if pw:
                env["DB_PASSWORD"] = pw
                _out("[INFO] 未设 DB_PASSWORD，沿用 UI 用例的本地连接口令")
        except Exception as e:
            _out("[WARN] 读取本地库口令失败，清理可能连不上库: %s" % str(e)[:80])
    return env


def run_cleanup(dry=False):
    """调公开版的 cleanup_test_data.py 清 UI 造数。

    覆盖依据（已核对脚本规则）：
      - task_no 形如 TK001..   -> 正则 ^TK[0-9]+$ 命中 transport_task
      - 名称/备注含 UISEED     -> PATTERNS 命中采购单/通关单/角色
    连带清 task 子表（temperature/exception/notice/driver_message/monitor/trace_record）。
    """
    path = next((p for p in CLEANUP_CANDIDATES if os.path.exists(p)), None)
    if not path:
        _out("[FAIL] 找不到清理脚本，候选路径：")
        for p in CLEANUP_CANDIDATES:
            _out("       %s" % os.path.normpath(p))
        return 2

    path = os.path.abspath(path)
    _rule("清理测试数据%s" % ("（dry-run，只看不删）" if dry else ""))
    _out("脚本: %s" % os.path.normpath(path))
    cmd = [sys.executable, path] + (["--dry-run"] if dry else [])
    r = subprocess.run(cmd, cwd=os.path.dirname(path), env=_db_env())
    if r.returncode != 0:
        _out("[WARN] 清理脚本退出码 %d，看上面的报错" % r.returncode)
        return 1
    if dry:
        _out("提示：dry-run 只是圈定范围，一行都没删。去掉 --cleanup-dry 才真删。")
    else:
        _out("删除前的数据已备份到同目录 backup_testdata_*.json")
    return 0


def _git_info():
    try:
        # 必须显式指定 utf-8：git 输出里含中文路径，Windows 默认 GBK 解码会在
        # 子线程里抛 UnicodeDecodeError（try/except 抓不到，只在控制台留一段红字）
        head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=15,
                              encoding="utf-8", errors="replace").stdout.strip()
        dirty = subprocess.run(["git", "-C", ROOT, "status", "--porcelain"],
                               capture_output=True, text=True, timeout=15,
                               encoding="utf-8", errors="replace").stdout.strip()
        if not head:
            return "未纳入 git"
        return "%s（未提交 %d 个文件）" % (head, len(dirty.splitlines())) if dirty else head
    except Exception:
        return "未纳入 git"


def _env_snapshot(base_url, total, headless=False):
    import platform
    import pytest
    exe = _allure_exe()
    # --headless 只通过环境变量传给 pytest 子进程，本进程的 config 早已 import，
    # 直接读 config.HEADLESS 会永远是 False，必须显式接收参数。
    mode = "headless" if (headless or os.getenv("HEADLESS", "").lower() == "true") \
        else "有界面（Chrome 窗口）"
    return {
        "执行时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "解释器": "%s (%s)" % (sys.version.split()[0], sys.executable),
        "操作系统": platform.platform(),
        "pytest": pytest.__version__,
        "selenium": _cmd_version([sys.executable, "-c", "import selenium;print(selenium.__version__)"]),
        "allure": _cmd_version(["cmd", "/c", exe, "--version"]) if exe else "未安装",
        "浏览器模式": mode,
        "应用基址": base_url,
        "用例总数": "%s 条" % total,
        "代码版本": _git_info(),
        "工作目录": ROOT,
    }


def _shot_for(case_name):
    """失败截图由 conftest 的 makereport 钩子存成 img/FAIL_<用例名>_<时间戳>.png"""
    import glob
    hits = sorted(glob.glob(os.path.join(ROOT, "img", "FAIL_%s_*" % case_name)))
    return os.path.basename(hits[-1]) if hits else ""


def _rate(passed, total):
    return "%.1f%%" % (passed * 100.0 / total) if total else "-"


def _write_report(out_md, out_json, env, st, scope="UI 全量（script/）"):
    lines = []
    a = lines.append
    total, passed = st["total"], st["passed"]

    a("# UI 自动化测试执行报告")
    a("")
    a("> 生成时间：%s　|　通过率：%s　|　总耗时：%.1fs"
      % (env["执行时间"], _rate(passed, total), st["cost"]))
    a("")

    a("## 一、环境快照")
    a("")
    a("| 项 | 值 |")
    a("|---|---|")
    for k, v in env.items():
        a("| %s | %s |" % (k, v))
    a("")

    a("## 二、执行概要")
    a("")
    a("| 指标 | 数值 |")
    a("|---|---|")
    a("| 执行用例 | %d 条 |" % total)
    a("| 通过 | %d 条 |" % passed)
    a("| 失败 | %d 条 |" % st["failed"])
    a("| 错误 | %d 条 |" % st["errors"])
    a("| 跳过 | %d 条 |" % st["skipped"])
    a("| 通过率 | %s |" % _rate(passed, total))
    a("| 总耗时 | %.1f 秒 |" % st["cost"])
    a("")

    a("## 三、测试范围")
    a("")
    a("Selenium 页面级自动化，覆盖 B 端后台 18 个页面与 H5 三端：登录分流、单据流转、"
      "温控曲线、通关放行、溯源时间线、权限按钮守卫、表单校验、分页契约。"
      "用例按 21 个文件组织，见 `script/test_01` ~ `test_21`。")
    a("")
    a("**不含**：性能压测、多浏览器兼容（只跑 Chrome）、视觉像素比对。")
    a("")

    a("## 四、结果表")
    a("")
    a("| 套件 | 条数 | 通过 | 失败 | 跳过 | 错误 | 通过率 | 耗时 |")
    a("|---|---|---|---|---|---|---|---|")
    a("| %s | %d | %d | %d | %d | %d | %s | %.1fs |"
      % (scope, total, passed, st["failed"], st["skipped"], st["errors"], _rate(passed, total), st["cost"]))
    a("")

    a("## 五、失败明细")
    a("")
    bad = [c for c in st["cases"] if c["status"] in ("failed", "error")]
    if not bad:
        a("无失败用例。")
    else:
        a("| 用例 | 状态 | 摘要 | 失败截图 |")
        a("|---|---|---|---|")
        for c in bad:
            msg = (c.get("message") or "").replace("|", "\\|")[:200]
            shot = _shot_for(c["name"])
            a("| %s | %s | %s | %s |"
              % (c["name"], c["status"], msg or "-", ("img/%s" % shot) if shot else "未生成"))
        a("")
        a("> 失败截图由 conftest 的 `pytest_runtest_makereport` 钩子自动保存到 `img/FAIL_<用例名>_<时间戳>.png`。")
    a("")

    a("## 六、结论与风险")
    a("")
    if st["failed"] or st["errors"]:
        a("- 本次存在失败：%d 条失败 / %d 条错误，逐条见上表，未修改任何断言。" % (st["failed"], st["errors"]))
    else:
        a("- 本次全部通过（%d/%d）。" % (passed, total))
    a("- 结果来自本次实跑，未引用历史数据。")
    # 不写死接口层条数：接口工程会随回归补例增长（结项 157 → 现 204），
    # 这句话每轮都写进 UI 报告，硬编码一次过几天就错，且错在交付物里。
    a("- UI 层只验证界面与交互；业务规则的正确性以接口层为准，两层结论需一起看。")
    a("- 已知不稳定项：连续操作时 toast 读取可能命中上一条（TD-02），失败先查 DB 再判产品缺陷。")
    a("")

    os.makedirs(os.path.dirname(os.path.abspath(out_md)) or ROOT, exist_ok=True)
    with open(out_md, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines))

    payload = {"generated_at": env["执行时间"], "env": env,
               "totals": {k: st[k] for k in ("total", "passed", "failed", "skipped", "errors", "cost")},
               "failures": [{"case": c, "screenshot": _shot_for(c["name"])} for c in bad]}
    with open(out_json, "w", encoding="utf-8", newline="") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return out_md, out_json


def main():
    ap = argparse.ArgumentParser(
        description="UI 自动化统一入口（不改动现有用例文件）",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case", default=None, help="用例名过滤（pytest -k）")
    ap.add_argument("--check", action="store_true", help="只体检")
    ap.add_argument("--fail-fast", action="store_true", help="首个失败即停")
    ap.add_argument("--headless", action="store_true", help="无头模式（等价 HEADLESS=true）")
    ap.add_argument("--report", action="store_true",
                    help="生成全套报告：allure-results + 离线 HTML + junit + summary.json + md")
    ap.add_argument("--allure-dir", default=None, help="allure 原始结果目录")
    ap.add_argument("--md", default=None, help="Markdown 报告输出路径")
    ap.add_argument("--cleanup", action="store_true",
                    help="跑完清理 UI 造数（删前自动备份 JSON）；单独用则只清理")
    ap.add_argument("--cleanup-dry", action="store_true",
                    help="只预览清理范围，不删")
    args = ap.parse_args()

    check_runtime()

    import config
    base_url = config.BASE_URL

    _rule("UI 自动化 run.py")
    _out("解释器: %s" % sys.executable)
    _out("目录  : %s" % ROOT)

    # 只清理：没要求跑用例 / 出报告时，跳过体检与执行
    only_cleanup = (args.cleanup or args.cleanup_dry) and not (
        args.check or args.report or args.case or args.fail_fast or args.md)
    if only_cleanup:
        rc = run_cleanup(dry=args.cleanup_dry and not args.cleanup)
        _rule()
        _out("总结果：%s" % ("清理完成" if rc == 0 else "清理失败，见上方报错"))
        return 0 if rc == 0 else 1

    ok = preflight(base_url)
    if args.check:
        return 0 if ok else 1
    if not ok:
        _out("体检未通过，已中止。")
        return 1

    out_dir = os.path.join(ROOT, "report")
    allure_dir = args.allure_dir
    md_path = args.md
    json_path = None
    junit = None
    if args.report:
        os.makedirs(out_dir, exist_ok=True)
        allure_dir = allure_dir or os.path.join(out_dir, "allure-results")
        junit = os.path.join(out_dir, "ui_all.xml")
        md_path = md_path or os.path.join(out_dir, "UI自动化执行报告_%s.md" % time.strftime("%Y%m%d_%H%M"))
        json_path = os.path.join(out_dir, "summary.json")
    if allure_dir:
        os.makedirs(allure_dir, exist_ok=True)

    # 不管出不出报告，都导一份 junit 用来统计；否则汇总只能是 0
    import tempfile
    tmp_dir = None
    stat_xml = junit
    if not stat_xml:
        tmp_dir = tempfile.mkdtemp(prefix="ui_run_")
        stat_xml = os.path.join(tmp_dir, "junit.xml")

    cmd = [sys.executable, "-m", "pytest", "script", "-q", "-p", "no:cacheprovider"]
    cmd += ["--junitxml", stat_xml]
    if allure_dir:
        cmd += ["--alluredir", allure_dir]
    if args.case:
        cmd += ["-k", args.case]
    if args.fail_fast:
        cmd += ["-x"]

    env = os.environ.copy()
    if args.headless:
        env["HEADLESS"] = "true"

    _rule("执行 UI")
    t0 = time.time()
    r = subprocess.run(cmd, cwd=ROOT, env=env)
    cost = time.time() - t0

    st = _parse_junit(stat_xml) if os.path.exists(stat_xml) else _parse_junit("")
    if tmp_dir:
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)
    st["cost"] = cost

    _rule("汇总")
    _out("通过 %d / 失败 %d / 跳过 %d / 错误 %d    用时 %.1fs"
         % (st["passed"], st["failed"], st["skipped"], st["errors"], cost))
    bad = [c for c in st["cases"] if c["status"] in ("failed", "error")]
    for c in bad[:15]:
        _out("  FAILED %s" % c["name"])
    if len(bad) > 15:
        _out("  ... 另有 %d 条" % (len(bad) - 15))

    if args.report or md_path:
        env_snap = _env_snapshot(base_url, st["total"], args.headless)
        md_path = md_path or os.path.join(out_dir, "UI自动化执行报告_%s.md" % time.strftime("%Y%m%d_%H%M"))
        json_path = json_path or os.path.splitext(md_path)[0] + ".json"
        scope = ("UI 筛选（-k %s）" % args.case) if args.case else "UI 全量（script/）"
        md, js = _write_report(md_path, json_path, env_snap, st, scope)
        _rule("报告产物")
        _out("Markdown     : %s" % md)
        _out("汇总 JSON    : %s" % js)
        if args.report:
            _out("allure 原始  : %s" % allure_dir)
            _out("junit XML    : %s" % junit)
            _allure_generate(allure_dir, os.path.join(out_dir, "allure-report"))

    rc_clean = 0
    if args.cleanup or args.cleanup_dry:
        # 报告先落盘再清理：失败截图、断言摘要都可能引用库里状态
        rc_clean = run_cleanup(dry=args.cleanup_dry and not args.cleanup)

    _rule()
    passed_all = r.returncode == 0 and not st["failed"] and not st["errors"]
    _out("总结果：%s" % ("全部通过" if passed_all else "有失败，见上方明细"))
    if args.cleanup or args.cleanup_dry:
        _out("清理结果：%s" % ("完成" if rc_clean == 0 else "失败，看上方报错"))
    return 0 if (passed_all and rc_clean == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
