#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""接口自动化统一入口。

不改动任何现有文件，只负责：体检 -> 跑用例 -> 汇总。
解释器只用 D:\\python\\python.exe（本机唯一装齐依赖的那个），缺包直接报，不自动切换。

常用：
    D:\\python\\python.exe run.py          跑默认批次（config.WORKSHEET，默认 批D_全量API）
    python run.py --sheet all             五个批次依次全跑，出汇总表
    python run.py --sheets                列出全部批次及条数
    python run.py --sheet 批A_权限与会话    指定批次
    python run.py --case TC-TEMP-009      只跑匹配的用例（pytest -k）
    python run.py --check                 只体检，不跑用例
    python run.py --suite all             主用例 + H5 专项 + 行为确认
    python run.py --cleanup               跑完自动清理测试遗留数据（删前备份 JSON）
    python run.py --suite none --cleanup-dry   只看清理范围，不删
    python run.py --suite h5              只跑 H5 多角色（脚本模式）
    python run.py --suite confirm         只跑行为确认（脚本模式）
    python run.py --base-url http://127.0.0.1:8084
    python run.py --fail-fast             首个失败即停
    python run.py --junitxml report/junit.xml

退出码：0 全通过；1 有用例失败/体检不过；2 环境不满足（缺依赖/缺数据）。
"""
import argparse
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

    _rule()
    _out("体检结论：%s" % ("通过，可以跑" if ok else "未通过，先修上面的 FAIL"))
    return ok


def _parse_junit(path):
    """返回 (总数, 通过, 失败, 跳过, 错误, 失败用例名列表)。"""
    import xml.etree.ElementTree as ET
    root = ET.parse(path).getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    if suite is None:
        return 0, 0, 0, 0, 0, []
    total = int(suite.get("tests", 0))
    fail = int(suite.get("failures", 0))
    err = int(suite.get("errors", 0))
    skip = int(suite.get("skipped", 0))
    passed = total - fail - err - skip
    ids = [tc.get("name") for tc in suite.iter("testcase")
           if tc.find("failure") is not None or tc.find("error") is not None]
    return total, passed, fail, skip, err, ids


def run_sheet(sheet, case, base_url, fail_fast, junit_out=None):
    """跑一个批次（子进程）。返回 (rc, 用时, (总数, 通过, 失败, 跳过, 错误, 失败名))。"""
    tmpdir = tempfile.mkdtemp(prefix="cc_run_")
    xml = os.path.join(tmpdir, "junit.xml")
    args = ["-q", "--no-header", "-p", "no:cacheprovider",
            "-W", "ignore::pytest.PytestConfigWarning",   # pytest.ini 里 python_methods 不是合法项
            "testcases/test_cases.py", "--junitxml", xml]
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

    stats = _parse_junit(xml) if os.path.exists(xml) else (0, 0, 0, 0, 0, [])
    if junit_out:
        os.makedirs(os.path.dirname(os.path.abspath(junit_out)) or ROOT, exist_ok=True)
        try:
            shutil.copyfile(xml, junit_out)
        except Exception as e:
            _out("[WARN] junit 导出失败: %s" % e)
    shutil.rmtree(tmpdir, ignore_errors=True)
    return r.returncode, cost, stats


def run_api(sheets, case, base_url, fail_fast, junitxml):
    """跑一个或多个批次；多批次时出汇总表。"""
    rows = []
    rc = 0
    for sheet in sheets:
        jp = None
        if junitxml:
            if len(sheets) == 1:
                jp = os.path.join(ROOT, junitxml)
            else:
                base, ext = os.path.splitext(os.path.join(ROOT, junitxml))
                jp = "%s.%s%s" % (base, sheet, ext or ".xml")
        r, cost, (total, passed, fail, skip, err, ids) = run_sheet(
            sheet, case, base_url, fail_fast, jp)
        if r not in (0, 5):
            rc = 1
        if r == 5 and total == 0:
            _out("   [WARN] 没有用例匹配过滤条件（-k %s）" % (case or "-"))
        rows.append((sheet, total, passed, fail, skip, err, cost))
        if len(sheets) == 1:
            _out("")
            _rule("汇总")
            _out("通过 %d / 失败 %d / 跳过 %d / 错误 %d    用时 %.1fs"
                 % (passed, fail, skip, err, cost))
            for nid in ids[:15]:
                _out("  FAILED %s" % nid)
            if len(ids) > 15:
                _out("  ... 另有 %d 条，见上方 pytest 输出" % (len(ids) - 15))
            if fail or err:
                rc = 1

    if len(sheets) > 1:
        _rule("汇总")
        _out("%-22s %5s %5s %5s %5s %5s %8s" % ("批次", "条数", "通过", "失败", "跳过", "错误", "用时"))
        _out("-" * 64)
        for sheet, total, passed, fail, skip, err, cost in rows:
            _out("%-22s %5d %5d %5d %5d %5d %7.1fs"
                 % (sheet, total, passed, fail, skip, err, cost))
        _out("-" * 64)
        _out("%-22s %5d %5d %5d %5d %5d %7.1fs" % (
            "合计",
            sum(r[1] for r in rows), sum(r[2] for r in rows), sum(r[3] for r in rows),
            sum(r[4] for r in rows), sum(r[5] for r in rows), sum(r[6] for r in rows)))
    return rc


def run_script(script):
    """H5 专项 / 行为确认 是脚本式（没有 test_ 函数），直接当脚本执行。"""
    path = os.path.join(ROOT, "testcases", script)
    _rule("执行 %s" % script)
    t0 = time.time()
    r = subprocess.run([sys.executable, path], cwd=ROOT)
    _out("== %s 结束，退出码 %d，用时 %.1fs" % (script, r.returncode, time.time() - t0))
    return 0 if r.returncode == 0 else 1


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

    ok = preflight(base_url, sheet if args.suite in ("api", "all") else None, info)
    if args.check:
        return 0 if ok else 1
    if not ok:
        _out("体检未通过，已中止。要跳过硬跑：先修环境。")
        return 1

    rc = 0
    if args.suite in ("api", "all"):
        sheets = list(info.keys()) if want_all else [sheet]
        if want_all and info is None:
            return 2
        rc |= run_api(sheets, args.case, base_url, args.fail_fast, args.junitxml)
    if args.suite in ("h5", "all"):
        rc |= run_script("test_h5_multirole.py")
    if args.suite in ("confirm", "all"):
        rc |= run_script("test_behavior_confirm.py")
    if args.cleanup or args.cleanup_dry:
        rc |= run_cleanup(dry=args.cleanup_dry and not args.cleanup)

    _rule()
    _out("总结果：%s" % ("全部通过" if rc == 0 else "有失败，见上方明细"))
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
