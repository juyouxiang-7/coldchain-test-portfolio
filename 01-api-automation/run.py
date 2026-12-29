#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""接口自动化统一入口。

职责：体检 -> 跑用例 -> 汇总 ->（可选）出报告 ->（可选）清理测试数据。
解释器只用 D:\\python\\python.exe（本机唯一装齐依赖的那个），缺包直接报，不自动切换。

常用：
    python run.py                          跑默认批次（config.WORKSHEET，默认 批D_全量API）
    python run.py --sheet all              五个批次依次全跑，出汇总表
    python run.py --sheets                 列出全部批次及条数
    python run.py --sheet 批A_权限与会话     指定批次
    python run.py --case TC-AUTH-001       只跑匹配的用例（pytest -k）
    python run.py --check                  只体检，不跑用例
    python run.py --suite all              主用例 + H5 专项 + 行为确认
    python run.py --suite h5               只跑 H5 多角色（脚本模式）
    python run.py --suite confirm          只跑行为确认（脚本模式）
    python run.py --report                 出全套报告（allure + junit + summary.json + md）
    python run.py --sheet all --report --cleanup   跑完出报告并清库
    python run.py --suite none --cleanup-dry       只预览清理范围，不删
    python run.py --base-url http://127.0.0.1:8084
    python run.py --fail-fast              首个失败即停
    python run.py --junitxml report/junit.xml

退出码：0 全通过；1 有用例失败/体检不过/清理失败；2 环境不满足（缺依赖/缺数据）。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

REQUIRED = ["requests", "pymysql", "openpyxl", "allure", "jinja2", "pytest"]
# 本机唯一装齐依赖的解释器；不再自动切换，缺包就直接报
PY_HINT = r"D:\python\python.exe"

# 每个批次在独立子进程里跑：test_cases.py 在 import 时就把 Excel 读进内存了，
# 同进程连跑多个批次会复用第一次的数据，必须切进程。
_WRAPPER = (
    "import os, sys\n"
    "sys.path.insert(0, os.getcwd())\n"
    "import config.config as cfg\n"
    "if os.getenv('CC_BASE_URL'): cfg.BASE_URL = os.getenv('CC_BASE_URL').rstrip('/')\n"
    "for _r, _e in (('admin','CC_ADMIN_PASSWORD'),('dispatcher','CC_DISPATCHER_PASSWORD'),"
    "('viewer','CC_VIEWER_PASSWORD')):\n"
    "    _v = os.getenv(_e)\n"
    "    if _v and _r in cfg.USERS: cfg.USERS[_r]['password'] = _v\n"
    "for _a, _e in (('DB_HOST','CC_DB_HOST'),('DB_PORT','CC_DB_PORT'),('DB_USER','CC_DB_USER'),"
    "('DB_PASSWORD','CC_DB_PASSWORD'),('DB_NAME','CC_DB_NAME')):\n"
    "    _v = os.getenv(_e)\n"
    "    if _v: setattr(cfg, _a, int(_v) if _a == 'DB_PORT' else _v)\n"
    "import pytest\n"
    "sys.exit(pytest.main(sys.argv[1:]))\n"
)


def _out(msg=""):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(msg, flush=True)


def _rule(title=""):
    _out("-" * 64 + (("\n" + title) if title else ""))


def missing_deps():
    """返回当前解释器缺失的模块列表。"""
    import importlib.util
    return [m for m in REQUIRED if importlib.util.find_spec(m) is None]


def check_runtime():
    """只检查依赖，不切换解释器。"""
    bad = missing_deps()
    if not bad:
        return
    _out("[FAIL] 当前解释器缺依赖: %s" % ", ".join(bad))
    _out("       当前解释器: %s" % sys.executable)
    _out("       用这一个跑: %s" % PY_HINT)
    _out("       或补依赖  : %s -m pip install %s" % (sys.executable, " ".join(bad)))
    sys.exit(2)


def load_workbook_info(workbook_path):
    """返回 {sheet: 用例条数}；文件不存在返回 None。"""
    if not os.path.exists(workbook_path):
        return None
    from openpyxl import load_workbook
    wb = load_workbook(workbook_path, read_only=True)
    try:
        info = {}
        for ws in wb.worksheets:
            keys = [c.value for c in next(ws.iter_rows(min_row=2, max_row=2))]
            try:
                flag = keys.index("is_true")
            except ValueError:
                info[ws.title] = 0
                continue
            n = 0
            for row in ws.iter_rows(min_row=3, values_only=True):
                if len(row) > flag and row[flag] is True:
                    n += 1
            info[ws.title] = n
        return info
    finally:
        wb.close()


def http_ping(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read(200)
    except urllib.error.HTTPError as e:
        return e.code, e.read(200)
    except Exception as e:
        return None, str(e).encode()


def run_precheck(sheet):
    """用例表预检（utils/precheck.py）：把「跑起来才炸」的表格数据错拦在 pytest 之前。

    只读：不连库、不发请求。有阻断项(ERROR)返回 (False, 输出)；WARN 不影响。
    sheet 为空 / ALL 时按 SHEET_ORDER 全量检查 6 个 Sheet。
    """
    env = os.environ.copy()
    env["WORKSHEET"] = "ALL" if (not sheet or str(sheet).strip().upper() == "ALL") else str(sheet)
    try:
        r = subprocess.run([sys.executable, os.path.join(ROOT, "utils", "precheck.py")],
                           cwd=ROOT, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001 预检脚本起不来本身就是阻断项
        return False, "预检脚本执行失败：%s" % e
    return r.returncode == 0, (r.stdout or "") + (r.stderr or "")


def preflight(base_url, sheet, info):
    """体检。返回 True 表示可以跑。"""
    ok = True
    _rule("1. 数据文件")
    wb_path = os.path.join(ROOT, "data", "测试数据.xlsx")
    if info is None:
        _out("[FAIL] 找不到 %s" % wb_path)
        ok = False
    else:
        _out("[ OK ] 测试数据.xlsx，共 %d 个批次 / %d 条用例"
             % (len(info), sum(info.values())))
        if sheet and sheet not in info:
            _out("[FAIL] 批次「%s」不存在。可选：%s" % (sheet, " / ".join(info)))
            ok = False
        elif sheet:
            _out("[ OK ] 批次「%s」%d 条" % (sheet, info[sheet]))

    _rule("2. 应用可达")
    st, body = http_ping(base_url + "/index.html")
    if st == 200:
        _out("[ OK ] GET /index.html -> 200")
    else:
        _out("[FAIL] GET /index.html -> %s（应用没起？）" % st)
        ok = False
    st, body = http_ping(base_url + "/driver/list")
    text = (body or b"").decode("utf-8", "ignore")
    if st == 401 and '"code":401' in text.replace(" ", ""):
        _out("[ OK ] 未登录 /driver/list -> 401 JSON")
    elif st is None:
        _out("[FAIL] /driver/list 不可达: %s" % text[:60])
        ok = False
    else:
        _out("[WARN] 未登录 /driver/list -> %s，预期 401 JSON（会话可能没隔离）" % st)

    _rule("3. 数据库")
    try:
        from config.config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
        import pymysql
        conn = pymysql.connect(host=DB_HOST, port=DB_PORT, user=DB_USER,
                               password=DB_PASSWORD, database=DB_NAME,
                               charset="utf8mb4", autocommit=True)
        try:
            with conn.cursor() as cur:
                cur.execute("select version(), @@datadir")
                ver, datadir = cur.fetchone()
                cur.execute("select count(*) from information_schema.tables "
                            "where table_schema=%s", (DB_NAME,))
                n = cur.fetchone()[0]
            _out("[ OK ] MySQL %s / %d 张表" % (ver, n))
            if ver.upper().startswith("10."):
                _out("[WARN] 版本号像 MariaDB，用例里的 SQL 语法可能不符")
        finally:
            conn.close()
    except Exception as e:
        _out("[WARN] 库连不上：%s" % str(e)[:80])
        _out("       带 SQL 断言的用例会失败；先确认 MySQL 与服务端口")

    _rule("4. 用例表预检")
    pc_ok, pc_out = run_precheck(sheet)
    if pc_ok:
        # 只回显汇总行；逐行明细留给单独跑 WORKSHEET=ALL python utils/precheck.py
        summary = [l.strip() for l in pc_out.splitlines() if l.strip().startswith("全量汇总")]
        if not summary:
            summary = [l.strip() for l in pc_out.splitlines()
                       if l.strip().startswith(("合计", "无问题"))]
        for l in summary[-1:]:
            _out("[ OK ] " + l)
        _out("[ OK ] 用例表无阻断项（明细：WORKSHEET=ALL python utils/precheck.py）")
    else:
        ok = False
        _out("[FAIL] 用例表预检有阻断项，先改表再跑 pytest（只读，不连库不发请求）：")
        for l in pc_out.splitlines():
            if "[ERROR]" in l or "[FATAL]" in l or l.strip().startswith(("全量汇总",)):
                _out("       " + l.strip())

    _rule()
    _out("体检结论：%s" % ("通过，可以跑" if ok else "未通过，先修上面的 FAIL"))
    return ok


def _parse_junit(path):
    """解析 junit，返回 dict：total/passed/failed/skipped/errors/cases[]。"""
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
        # 不能用 `tc.find("failure") or tc.find("error")`：<failure> 无子元素，len()==0，
        # Element 布尔值为 False，or 会短路成 None，失败用例会被误记成 passed。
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


def run_sheet(sheet, case, base_url, fail_fast, junit_out=None, allure_dir=None):
    """跑一个批次（子进程）。返回 dict（含 rc / cost / 统计 / 用例明细）。"""
    tmpdir = tempfile.mkdtemp(prefix="cc_run_")
    xml = os.path.join(tmpdir, "junit.xml")
    args = ["-q", "--no-header", "-p", "no:cacheprovider",
            "testcases/test_cases.py", "--junitxml", xml]
    if allure_dir:
        os.makedirs(allure_dir, exist_ok=True)
        args += ["--alluredir", allure_dir]
    if case:
        args += ["-k", case]
    if fail_fast:
        args += ["-x"]

    env = os.environ.copy()
    env["WORKSHEET"] = sheet
    env["CC_BASE_URL"] = base_url
    for k in ("ADMIN_PASSWORD", "DISPATCHER_PASSWORD", "VIEWER_PASSWORD",
              "DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"):
        if os.getenv(k):
            env["CC_" + k] = os.environ[k]

    _out("")
    _out("== 批次: %s | 过滤: %s | 基址: %s" % (sheet, case or "-", base_url))
    t0 = time.time()
    r = subprocess.run([sys.executable, "-c", _WRAPPER] + args, cwd=ROOT, env=env)
    cost = time.time() - t0

    stats = _parse_junit(xml) if os.path.exists(xml) else _parse_junit("")
    stats.update({"sheet": sheet, "rc": r.returncode, "cost": cost})
    if junit_out:
        os.makedirs(os.path.dirname(os.path.abspath(junit_out)) or ROOT, exist_ok=True)
        try:
            shutil.copyfile(xml, junit_out)
        except Exception as e:
            _out("[WARN] junit 导出失败: %s" % e)
    shutil.rmtree(tmpdir, ignore_errors=True)
    return stats


def run_api(sheets, case, base_url, fail_fast, junitxml, allure_dir=None):
    """跑一个或多个批次；多批次时出汇总表。返回 (rc, 每个批次的统计)。"""
    results = []
    rc = 0
    for sheet in sheets:
        jp = None
        if junitxml:
            if len(sheets) == 1:
                jp = os.path.join(ROOT, junitxml)
            else:
                base, ext = os.path.splitext(os.path.join(ROOT, junitxml))
                jp = "%s.%s%s" % (base, sheet, ext or ".xml")
        st = run_sheet(sheet, case, base_url, fail_fast, jp, allure_dir)
        if st["rc"] not in (0, 5):
            rc = 1
        if st["rc"] == 5 and st["total"] == 0:
            _out("   [WARN] 没有用例匹配过滤条件（-k %s）" % (case or "-"))
        results.append(st)

        if len(sheets) == 1:
            _out("")
            _rule("汇总")
            _out("通过 %d / 失败 %d / 跳过 %d / 错误 %d    用时 %.1fs"
                 % (st["passed"], st["failed"], st["skipped"], st["errors"], st["cost"]))
            bad = [c for c in st["cases"] if c["status"] in ("failed", "error")]
            for c in bad[:15]:
                _out("  FAILED %s" % c["name"])
            if len(bad) > 15:
                _out("  ... 另有 %d 条，见上方 pytest 输出" % (len(bad) - 15))
            if st["failed"] or st["errors"]:
                rc = 1
        else:
            _out("   -> 通过 %d / 失败 %d / 跳过 %d / 错误 %d，%.1fs"
                 % (st["passed"], st["failed"], st["skipped"], st["errors"], st["cost"]))

    if len(sheets) > 1:
        _rule("汇总")
        _out("%-22s %5s %5s %5s %5s %5s %8s" % ("批次", "条数", "通过", "失败", "跳过", "错误", "用时"))
        _out("-" * 64)
        for st in results:
            _out("%-22s %5d %5d %5d %5d %5d %7.1fs"
                 % (st["sheet"], st["total"], st["passed"], st["failed"],
                    st["skipped"], st["errors"], st["cost"]))
        _out("-" * 64)
        _out("%-22s %5d %5d %5d %5d %5d %7.1fs" % (
            "合计",
            sum(s["total"] for s in results), sum(s["passed"] for s in results),
            sum(s["failed"] for s in results), sum(s["skipped"] for s in results),
            sum(s["errors"] for s in results), sum(s["cost"] for s in results)))
    return rc, results


def run_script(script):
    """H5 专项 / 行为确认 是脚本式（没有 test_ 函数），直接当脚本执行并统计结果标记。"""
    path = os.path.join(ROOT, "testcases", script)
    _rule("执行 %s" % script)
    t0 = time.time()
    r = subprocess.run([sys.executable, path], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    cost = time.time() - t0
    out = (r.stdout or "") + (r.stderr or "")
    print(out, end="", flush=True)
    _out("== %s 结束，退出码 %d，用时 %.1fs" % (script, r.returncode, cost))

    def cnt(tag):
        return sum(1 for line in out.splitlines() if line.lstrip().startswith(tag))

    return {"sheet": script, "rc": r.returncode, "cost": cost,
            "total": cnt("[PASS]") + cnt("[FAIL]") + cnt("[QUALIFY]"),
            "passed": cnt("[PASS]"), "failed": cnt("[FAIL]"),
            "skipped": cnt("[QUALIFY]"), "errors": 0, "cases": []}


# ---------------------------------------------------------------- 报告产物
ALLURE_BATS = [r"D:\allure\bin\allure.bat", r"C:\allure\bin\allure.bat"]


def _allure_exe():
    exe = shutil.which("allure")
    if exe:
        return exe
    for p in ALLURE_BATS:
        if os.path.exists(p):
            return p
    return None


def _allure_generate(results_dir, report_dir):
    """allure generate：把 allure-results 变成可离线双击打开的静态 HTML。"""
    if not os.path.isdir(results_dir) or not os.listdir(results_dir):
        _out("[WARN] allure-results 为空，跳过 HTML 生成")
        return None
    exe = _allure_exe()
    if not exe:
        _out("[WARN] 找不到 allure 命令行，HTML 未生成；allure-results 已保留，可手工 generate")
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


def _cmd_version(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                           encoding="utf-8", errors="replace")
        txt = (r.stdout or "") + (r.stderr or "")
        return txt.strip().splitlines()[-1][:40] if txt.strip() else "?"
    except Exception:
        return "?"


def _db_info():
    try:
        from config.config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
        import pymysql
        conn = pymysql.connect(host=DB_HOST, port=DB_PORT, user=DB_USER,
                               password=DB_PASSWORD, database=DB_NAME, charset="utf8mb4")
        try:
            with conn.cursor() as cur:
                cur.execute("select version()")
                ver = cur.fetchone()[0]
                cur.execute("select count(*) from information_schema.tables "
                            "where table_schema=%s", (DB_NAME,))
                n = cur.fetchone()[0]
            return "%s / %s / %d 张表" % (DB_NAME, ver, n)
        finally:
            conn.close()
    except Exception as e:
        return "不可用（%s）" % str(e)[:60]


def _git_info():
    try:
        head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=15).stdout.strip()
        dirty = subprocess.run(["git", "-C", ROOT, "status", "--porcelain"],
                               capture_output=True, text=True, timeout=15).stdout.strip()
        if not head:
            return "未纳入 git"
        return "%s（未提交 %d 个文件）" % (head, len(dirty.splitlines())) if dirty else head
    except Exception:
        return "未纳入 git"


def _env_snapshot(base_url):
    import platform
    import pytest
    exe = _allure_exe()
    return {
        "执行时间": time.strftime("%Y-%m-%d %H:%M:%S"),
        "解释器": "%s (%s)" % (sys.version.split()[0], sys.executable),
        "操作系统": platform.platform(),
        "pytest": pytest.__version__,
        "allure": _cmd_version(["cmd", "/c", exe, "--version"]) if exe else "未安装",
        "应用基址": base_url,
        "数据库": _db_info(),
        "代码版本": _git_info(),
        "工作目录": ROOT,
    }


def _rate(passed, total):
    return "%.1f%%" % (passed * 100.0 / total) if total else "-"


def _write_report(out_md, out_json, title, env, results, notes=None):
    """生成 Markdown 报告 + 机器可读 summary.json。"""
    totals = {k: sum(r.get(k, 0) for r in results)
              for k in ("total", "passed", "failed", "skipped", "errors")}
    totals["cost"] = sum(r.get("cost", 0) for r in results)
    lines = []
    a = lines.append

    a("# %s" % title)
    a("")
    a("> 生成时间：%s　|　通过率：%s　|　总耗时：%.1fs"
      % (env["执行时间"], _rate(totals["passed"], totals["total"]), totals["cost"]))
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
    a("| 执行用例 | %d 条 |" % totals["total"])
    a("| 通过 | %d 条 |" % totals["passed"])
    a("| 失败 | %d 条 |" % totals["failed"])
    a("| 错误 | %d 条 |" % totals["errors"])
    a("| 跳过/观察 | %d 条 |" % totals["skipped"])
    a("| 通过率 | %s |" % _rate(totals["passed"], totals["total"]))
    a("| 总耗时 | %.1f 秒 |" % totals["cost"])
    a("")

    a("## 三、测试范围")
    a("")
    a("| 批次/套件 | 条数 | 说明 |")
    a("|---|---|---|")
    for r in results:
        a("| %s | %d | %s |" % (r["sheet"], r["total"], _range_note(r["sheet"])))
    a("")

    a("## 四、结果表")
    a("")
    a("| 批次/套件 | 条数 | 通过 | 失败 | 跳过 | 错误 | 通过率 | 耗时 |")
    a("|---|---|---|---|---|---|---|---|")
    for r in results:
        a("| %s | %d | %d | %d | %d | %d | %s | %.1fs |"
          % (r["sheet"], r["total"], r["passed"], r["failed"], r["skipped"],
             r["errors"], _rate(r["passed"], r["total"]), r["cost"]))
    a("| **合计** | **%d** | **%d** | **%d** | **%d** | **%d** | **%s** | **%.1fs** |"
      % (totals["total"], totals["passed"], totals["failed"], totals["skipped"],
         totals["errors"], _rate(totals["passed"], totals["total"]), totals["cost"]))
    a("")

    a("## 五、失败明细")
    a("")
    bad = [(r["sheet"], c) for r in results for c in r.get("cases", [])
           if c.get("status") in ("failed", "error")]
    if not bad:
        a("无失败用例。")
    else:
        a("| 批次 | 用例 | 状态 | 断言/异常摘要 |")
        a("|---|---|---|---|")
        for sheet, c in bad:
            msg = (c.get("message") or "").replace("|", "\\|")[:200]
            a("| %s | %s | %s | %s |" % (sheet, c.get("name"), c.get("status"), msg or "-"))
    a("")
    if notes:
        a("## 六、结论与风险")
        a("")
        for n in notes:
            a("- %s" % n)
        a("")

    os.makedirs(os.path.dirname(os.path.abspath(out_md)) or ROOT, exist_ok=True)
    with open(out_md, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(lines))

    payload = {"generated_at": env["执行时间"], "env": env,
               "totals": totals,
               "results": [{k: v for k, v in r.items() if k != "cases"} for r in results],
               "failures": [{"sheet": s, "case": c} for s, c in bad]}
    with open(out_json, "w", encoding="utf-8", newline="") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return out_md, out_json


def _range_note(sheet):
    table = {
        "批A_权限与会话": "登录/未登录拒绝/角色越权/会话失效",
        "批B_行为确认": "行为定性确认（无法稳定断言的观察项）",
        "批C_P0场景": "P0 主流程场景",
        "批D_全量API": "全量接口回归（默认批次）",
        "批E_REL矩阵": "数据关联完整性矩阵（外键+逻辑关联）",
        "test_h5_multirole.py": "H5 多角色专项（脚本模式）",
        "test_behavior_confirm.py": "行为确认专项（脚本模式）",
    }
    return table.get(sheet, "-")


# 清理脚本只认「测试前缀」，正式数据有保护名单，删前自动备份 JSON。
# 逻辑在 04-公开版的 _自动化/05-回归复验/cleanup_test_data.py，这里只负责调用，不重写删除规则。
CLEANUP_CANDIDATES = [
    os.path.join(ROOT, "..", "04-公开版", "_自动化", "05-回归复验", "cleanup_test_data.py"),
    os.path.join(ROOT, "..", "05-脚本备份", "scripts", "cleanup_test_data.py"),
]


def run_cleanup(dry=False):
    path = next((p for p in CLEANUP_CANDIDATES if os.path.exists(p)), None)
    if not path:
        _out("[FAIL] 找不到清理脚本，候选路径：")
        for p in CLEANUP_CANDIDATES:
            _out("       %s" % os.path.normpath(p))
        return 2

    import config.config as cfg
    env = os.environ.copy()
    for attr in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"):
        if not os.environ.get(attr):
            env[attr] = str(getattr(cfg, attr))

    _rule("清理测试数据%s" % ("（dry-run，只看不删）" if dry else ""))
    _out("脚本: %s" % os.path.normpath(path))
    cmd = [sys.executable, os.path.abspath(path)] + (["--dry-run"] if dry else [])
    r = subprocess.run(cmd, cwd=os.path.dirname(os.path.abspath(path)), env=env)
    if r.returncode != 0:
        _out("[WARN] 清理脚本退出码 %d，看上面的报错" % r.returncode)
        return 1
    if not dry:
        _out("提示：脚本已把删除前的数据备份成 JSON，在同目录 backup_testdata_*.json")
    return 0


def main():
    ap = argparse.ArgumentParser(
        description="接口自动化统一入口（不改动现有文件）",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheet", default=None,
                    help="批次名；填 all 则五个批次依次全跑，默认取 config.WORKSHEET")
    ap.add_argument("--case", default=None, help="用例编号过滤（传给 pytest -k）")
    ap.add_argument("--suite", default="api", choices=["api", "h5", "confirm", "all", "none"],
                    help="api=主用例(默认) h5=H5专项 confirm=行为确认 all=全跑 none=不跑用例")
    ap.add_argument("--base-url", default=None, help="应用基址，默认 config.BASE_URL")
    ap.add_argument("--sheets", action="store_true", help="只列出批次")
    ap.add_argument("--check", action="store_true", help="只体检")
    ap.add_argument("--fail-fast", action="store_true", help="首个失败即停")
    ap.add_argument("--junitxml", default=None, help="导出 JUnit XML（多批次时按批次加后缀）")
    ap.add_argument("--report", action="store_true",
                    help="生成全套报告：allure-results + allure 离线 HTML + junit + summary.json + md")
    ap.add_argument("--allure-dir", default=None, help="allure 原始结果目录（默认 report/allure-results）")
    ap.add_argument("--md", default=None, help="Markdown 报告输出路径（配合 --report 有默认值）")
    ap.add_argument("--cleanup", action="store_true", help="跑完清理测试遗留数据（删前自动备份）")
    ap.add_argument("--cleanup-dry", action="store_true",
                    help="只预览清理范围，不删；可单独用：--suite none --cleanup-dry")
    args = ap.parse_args()

    check_runtime()

    import config.config as cfg
    want_all = (args.sheet or "").lower() in ("all", "*")
    sheet = None if want_all else (args.sheet or cfg.WORKSHEET)
    base_url = (args.base_url or cfg.BASE_URL).rstrip("/")
    info = load_workbook_info(os.path.join(ROOT, "data", "测试数据.xlsx"))

    if args.sheets:
        if info is None:
            _out("[FAIL] 找不到 data/测试数据.xlsx")
            return 2
        _out("可用批次（%d 个，共 %d 条）：" % (len(info), sum(info.values())))
        for k, v in info.items():
            _out("  %-24s %3d 条%s" % (k, v, "   <- 当前" if k == sheet else ""))
        return 0

    _rule("接口自动化 run.py")
    _out("解释器: %s" % sys.executable)
    _out("目录  : %s" % ROOT)

    # 只清理（--suite none + --cleanup）：应用可能已经崩了，跳过体检直接清库
    only_cleanup = (args.cleanup or args.cleanup_dry) and args.suite == "none" and not (
        args.check or args.report or args.case or args.fail_fast or args.md)
    if only_cleanup:
        rc = run_cleanup(dry=args.cleanup_dry and not args.cleanup)
        _rule()
        _out("总结果：%s" % ("清理完成" if rc == 0 else "清理失败，见上方报错"))
        return 0 if rc == 0 else 1

    ok = preflight(base_url, sheet if args.suite in ("api", "all") else None, info)
    if args.check:
        return 0 if ok else 1
    if not ok:
        _out("体检未通过，已中止。要跳过硬跑：先修环境。")
        return 1

    # ---- 报告产物路径：--report 一次性铺好，也可单独覆盖
    out_dir = os.path.join(ROOT, "report")
    allure_dir = args.allure_dir
    md_path = args.md
    json_path = None
    if args.report:
        os.makedirs(out_dir, exist_ok=True)
        allure_dir = allure_dir or os.path.join(out_dir, "allure-results")
        if not args.junitxml:
            args.junitxml = os.path.join("report", "api_all.xml")
        md_path = md_path or os.path.join(out_dir, "接口自动化执行报告_%s.md" % time.strftime("%Y%m%d_%H%M"))
        json_path = os.path.join(out_dir, "summary.json")
    elif allure_dir:
        os.makedirs(allure_dir, exist_ok=True)

    rc = 0
    results = []
    if args.suite in ("api", "all"):
        if want_all and info is None:
            return 2
        if want_all:
            # 顺序必须固定，不能按 Excel 表页先后。
            # 实测页序是 批F → 批D → 批B → 批C → 批E → 批A：批F 有 40 条 pre_sql 造数
            # （含 99xxx 号段临时数据），排第一会把后面的统计断言全污染成「红也说不清是谁的锅」。
            # 与 utils/excel_util.py 的 SHEET_ORDER 共用一份：--sheet all 与 WORKSHEET=ALL
            # 两个入口顺序不一致的话，同一批用例在本地绿、在 CI 红，排查会绕很久。
            from utils.excel_util import SHEET_ORDER
            sheets = [s for s in SHEET_ORDER if s in info]
            # 未列进 SHEET_ORDER 的新表追加在末尾：新加 Sheet 不会被静默漏跑
            sheets += [s for s in info if s not in SHEET_ORDER]
        else:
            sheets = [sheet]
        r, results = run_api(sheets, args.case, base_url, args.fail_fast, args.junitxml, allure_dir)
        rc |= r
    if args.suite in ("h5", "all"):
        st = run_script("test_h5_multirole.py")
        results.append(st)
        rc |= 0 if st["rc"] == 0 else 1
    if args.suite in ("confirm", "all"):
        st = run_script("test_behavior_confirm.py")
        results.append(st)
        rc |= 0 if st["rc"] == 0 else 1
        # BUG-161 并发确认回归（脚本模式；环境/资源不满足时自行 [SKIP] 退出 0）
        st = run_script("test_confirm_concurrent.py")
        results.append(st)
        rc |= 0 if st["rc"] == 0 else 1
    if args.cleanup or args.cleanup_dry:
        rc |= run_cleanup(dry=args.cleanup_dry and not args.cleanup)

    if (args.report or md_path) and results:
        env = _env_snapshot(base_url)
        md_path = md_path or os.path.join(out_dir, "接口自动化执行报告_%s.md" % time.strftime("%Y%m%d_%H%M"))
        json_path = json_path or os.path.splitext(md_path)[0] + ".json"
        notes = [
            "本次结果为 %s 实跑产出，未引用历史数据。" % env["执行时间"],
            "失败用例按「产品缺陷 / 用例问题 / 环境问题」归类后再决定是否修，报告不修改断言。",
            "接口层用例含 SQL 断言，数据库不可用时相关用例必然失败，属环境问题。",
        ]
        md, js = _write_report(md_path, json_path, "接口自动化测试执行报告", env, results, notes)
        _rule("报告产物")
        _out("Markdown     : %s" % md)
        _out("汇总 JSON    : %s" % js)
        if args.report:
            _out("allure 原始  : %s" % allure_dir)
            _out("junit XML    : %s" % os.path.join(ROOT, args.junitxml))
            _allure_generate(allure_dir, os.path.join(out_dir, "allure-report"))

    _rule()
    _out("总结果：%s" % ("全部通过" if rc == 0 else "有失败，见上方明细"))
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
