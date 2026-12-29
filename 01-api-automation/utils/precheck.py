# -*- coding: utf-8 -*-
"""用例表预检（只读）：跑 pytest 之前，把「会红的数据错」一次性列出来。

================================================================================
为什么要有这个脚本（2026-12-13 实战）
================================================================================
本项目接口自动化是**数据驱动**：整个套件只有一个 test_api(case)，参数化所有行，
新增用例 = 在 data/cases/*.yml 里加一条。所以「数据本身」也是被测对象。

手填必然出三类错，而它们的报错**长得像产品缺陷**：
    1. 拼写错    sql 里 from 写成 form → MySQL 语法错，报错位置停在表名
    2. 空格错    method 填成 ' PUT'    → urllib3 抛 Method cannot contain non-token characters
    3. 隐性错    headers 键名 Content-Type 拼成 Conten-Type → 请求照样 200（框架自动补头），
                 换台严格的服务器就 415。**这种绿比红危险，因为它不会叫。**

实测：批F 第一批 3 条样板里 2 条红、1 条隐性错，全部来自手填，零产品缺陷。
一条一条在 pytest 里撞，每条要翻几十行栈才知道是哪条用例；预检一次全列出来。

================================================================================
用法
================================================================================
    cd 01-api-automation
    WORKSHEET=批F_温控回归 D:/python/python.exe utils/precheck.py
    WORKSHEET=批F_温控回归 D:/python/python.exe utils/precheck.py --all   # 连留位不执行的行也查
    WORKSHEET=ALL        D:/python/python.exe utils/precheck.py           # 全量 6 个批次依次查

只读：不修改任何文件、不连数据库、不发请求。
退出码：0 = 无阻断项；1 = 有阻断项（WARN 不影响退出码，方便先看后改）
"""
import os
import re
import sys

# 直接 `python utils/precheck.py` 时，sys.path[0] 是 utils/ 而不是项目根目录，
# 会导致 from config.config import CASES_DIR 失败。这里显式把项目根加进来，
# 让脚本无论从哪个目录调用都能跑。
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from utils.excel_util import load_all, ordered_names

# 用例字段（YAML 的 key）。顺序只影响报告里排序，不再对应列号。
KEYS = ["is_true", "id", "feature", "story", "title", "method", "path", "headers",
        "params", "data", "json", "files", "check", "expected", "sql_check",
        "sql_expected", "jsonExdata", "sqlExdata", "prio", "role", "note", "pre_sql"]

# 每行必须有的字段（缺了必然跑不起来或跑起来没意义）
REQUIRED = ["id", "feature", "method", "path"]
# 有条件必填：查询/写接口至少要有一个断言
ASSERT_REQUIRED = ["check", "expected"]

METHOD_WHITELIST = {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}

# 可选列：老 Sheet 没有这些列也照样能跑，缺了给 WARN 不给 FATAL
OPTIONAL_KEYS = {"pre_sql", "jsonExdata", "sqlExdata"}

# 常见标准请求头，用于提示拼写错（不阻断，只 WARN）
HEADER_WHITELIST = {"content-type", "authorization", "cookie", "accept", "accept-encoding",
                    "accept-language", "user-agent", "referer", "origin", "host",
                    "x-requested-with", "content-length", "connection", "cache-control"}

# json 里这些字段应该是数字，写成字符串会削弱用例（服务端做类型转换时看不出问题）
# 注意 taskId 不在此列：本项目 taskId 是任务编号（TK-xxxx），本来就是字符串
NUMERIC_KEYS = {"id", "currentTemp", "minTemp", "maxTemp", "currentHumidity", "status",
                "price", "stock", "quantity", "pageNum", "pageSize", "orderId",
                "goodsId", "supplierId", "userId", "roleId"}

# sql_check 里常见的「少一个字母 / 顺序错」拼写错，抓到就 WARN
SQL_TYPO = [r"\bform\b", r"\bfro\b", r"\bfrm\b", r"\bselec\b", r"\bwher\b",
            r"\bupdat\b", r"\bdelet\b", r"\binser\b", r"\blmit\b", r"\bbetwen\b"]

PLACEHOLDER = re.compile(r"\{\{[^}]*\}\}")

# 结构断言前缀（2026-12-13 新增，见 asserts.py 顶部说明）
STRUCT_PREFIX = ("keys", "len", "sum", "list")


def _check_struct(rep, row_no, case, head, arg):
    """结构断言语法检查。写错时框架报的是 jsonpath 怪错，指向性很差，这里一次查清。"""
    cid = case.get("id")
    expected = case.get("expected")

    if not arg.startswith("$."):
        rep.add(row_no, "check", "ERROR",
                f"[{cid}] {head}: 后面的路径 {arg!r} 不是 $. 开头")

    if head in ("keys", "len", "sum") and expected in (None, ""):
        rep.add(row_no, "check", "ERROR",
                f"[{cid}] {head}: 必须有 expected（要查的键 / 长度 / 期望合计）")

    if head == "len" and expected not in (None, ""):
        if not str(expected).strip().lstrip("-").isdigit():
            rep.add(row_no, "check", "ERROR",
                    f"[{cid}] len: 的 expected 必须是整数，实际 {expected!r}")

    if head == "keys" and expected not in (None, ""):
        ks = [k.strip() for k in str(expected).split(",") if k.strip()]
        if not ks:
            rep.add(row_no, "check", "ERROR", f"[{cid}] keys: 没列出要检查的键")
        elif any(not k.replace("_", "").isalnum() for k in ks):
            rep.add(row_no, "check", "WARN",
                    f"[{cid}] keys: 里的键不像字段名：{ks}")

    if head == "sum":
        if not [p for p in arg.split(",") if p.strip()]:
            rep.add(row_no, "check", "ERROR", f"[{cid}] sum: 没写要相加的字段")
        if isinstance(expected, str):
            e = expected.strip()
            if e == "@db":
                if not case.get("sql_check"):
                    rep.add(row_no, "check", "ERROR",
                            f"[{cid}] sum 的 expected 写 @db 时必须配 sql_check（DB 才是期望值来源）")
            elif e.startswith("@") and not e.startswith("@$"):
                rep.add(row_no, "check", "ERROR",
                        f"[{cid}] sum 用 @ 引用响应值时必须写 @$.xxx，实际 {expected!r}")

    if head == "list":
        if arg.endswith("[*]"):
            rep.add(row_no, "check", "ERROR",
                    f"[{cid}] list: 的路径不能带 [*]（写 {arg[:-3]!r} 即可，"
                    f"框架会自己取整个数组；带上 [*] 取到的是第一个元素，不是数组）")
        sql = case.get("sql_check")
        if not sql:
            rep.add(row_no, "check", "ERROR",
                    f"[{cid}] list: 必须配 sql_check（多行查询），否则没有对比对象")
        elif "order by" not in str(sql).lower():
            rep.add(row_no, "sql_check", "WARN",
                    f"[{cid}] list 模式是逐项比对，SQL 必须 order by 且顺序与接口一致，"
                    f"否则会偶发红")
        if str(case.get("sql_expected") or "").strip() != "@all":
            rep.add(row_no, "sql_expected", "WARN",
                    f"[{cid}] list 模式的 sql_expected 建议写 @all（标记「DB 取全部行」），"
                    f"实际 {case.get('sql_expected')!r}")


class Report(object):
    def __init__(self, sheet, exec_rows, all_rows):
        self.sheet = sheet
        self.exec_rows = exec_rows
        self.all_rows = all_rows
        self.items = []          # (row_no, key, level, message)

    def add(self, row_no, key, level, message):
        self.items.append((row_no, key, level, message))

    def count(self, level):
        return sum(1 for i in self.items if i[2] == level)


def _render_for_eval(text):
    """把 jinja 占位符换成合法字面量，避免预检把「模板变量」误判成语法错。"""
    return PLACEHOLDER.sub("PLACEHOLDER", str(text))


def _try_eval(value):
    """能 eval 就返回 (True, 结果)；不能返回 (False, 异常信息)。"""
    try:
        return True, eval(_render_for_eval(value))
    except Exception as e:  # noqa: BLE001  预检就是要吞掉任何异常
        return False, f"{type(e).__name__}: {e}"


def _check_row(case, rep, row_no):
    """case：一条用例的 dict（YAML 里的一条）。row_no：该批 YAML 里的第几条（1 起）。"""

    # ---- 1. 执行开关 ----
    is_true = case.get("is_true")
    if not isinstance(is_true, bool):
        rep.add(row_no, "is_true", "ERROR",
                f"不是真布尔（实际 {type(is_true).__name__}: {is_true!r}）→ "
                f"YAML 里写成字符串 \"true\" 会被静默跳过，收集 0 条；写 true 不要加引号")

    if is_true is not True:
        return  # 留位不执行的行，只查执行开关

    # ---- 2. 必填 ----
    for k in REQUIRED:
        if case.get(k) in (None, ""):
            rep.add(row_no, k, "ERROR", "必填为空，该行跑不起来")

    # ---- 3. 方法名 ----
    method = case.get("method")
    if isinstance(method, str):
        if method != method.strip():
            rep.add(row_no, "method", "ERROR",
                    f"含首尾空格 {method!r} → urllib3 会抛 "
                    f"Method cannot contain non-token characters")
        if method.strip().upper() not in METHOD_WHITELIST:
            rep.add(row_no, "method", "ERROR",
                    f"{method!r} 不在白名单 {sorted(METHOD_WHITELIST)}")
        if method.strip() != method.strip().upper():
            rep.add(row_no, "method", "WARN", f"{method!r} 不是大写（框架会转，但建议直接写大写）")

    # ---- 4. 路径 ----
    path = case.get("path")
    if isinstance(path, str):
        if not path.strip().startswith("/"):
            rep.add(row_no, "path", "ERROR", f"{path!r} 不以 / 开头，拼出来的 URL 会缺斜杠")
        if path != path.strip():
            rep.add(row_no, "path", "WARN", f"含首尾空格 {path!r}")

    # ---- 5. 请求体/头能否解析 ----
    for k in ("headers", "params", "data", "json", "files"):
        v = case.get(k)
        if v in (None, ""):
            continue
        if k == "json" and str(v).startswith("raw:"):
            continue
        ok, detail = _try_eval(v)
        if not ok:
            rep.add(row_no, k, "ERROR", f"无法解析（框架用 eval）：{detail}；原文 {str(v)[:80]!r}")

    # ---- 6. headers 键名拼写（隐性错，不阻断）----
    h = case.get("headers")
    if h:
        ok, parsed = _try_eval(h)
        if ok and isinstance(parsed, dict):
            for hk in parsed.keys():
                if hk.lower() not in HEADER_WHITELIST and not hk.lower().startswith("x-"):
                    rep.add(row_no, "headers", "WARN",
                            f"键名 {hk!r} 不像标准请求头 → 拼错的头不会报错，"
                            f"会被框架自动补的正确头覆盖（假绿）")

    # ---- 7. json 里数字字段被写成字符串 ----
    j = case.get("json")
    if j and not str(j).startswith("raw:"):
        ok, parsed = _try_eval(j)
        if ok and isinstance(parsed, dict):
            for jk, jv in parsed.items():
                if jk in NUMERIC_KEYS and isinstance(jv, str) and jv != "PLACEHOLDER":
                    rep.add(row_no, "json", "WARN",
                            f"{jk}={jv!r} 是字符串，服务端会替你做类型转换 → "
                            f"测不出类型问题，建议写数字 {jv}")

    # ---- 8. 断言 ----
    # list: 模式用 sql_expected=@all 表达期望，不需要填 expected，所以跳过这条必填
    for k in ASSERT_REQUIRED:
        if k == "expected" and isinstance(case.get("check"), str) \
                and case["check"].strip().lower().startswith("list:"):
            continue
        if case.get(k) in (None, ""):
            rep.add(row_no, k, "WARN", "为空 → 这条用例没有断言，跑绿了也证明不了什么")
    chk = case.get("check")
    if chk:
        cs = str(chk).strip()
        if "：" in cs or "，" in cs:
            rep.add(row_no, "check", "ERROR",
                    f"用了中文标点 {cs!r} → 框架只认英文冒号/逗号；"
                    f"结构断言的冒号写错会静默退化成 jsonpath，报错完全对不上原因")
        else:
            head, _, arg = cs.partition(":")
            head = head.strip().lower()
            if head in STRUCT_PREFIX:
                _check_struct(rep, row_no, case, head, arg.strip())
            elif not cs.startswith("$."):
                rep.add(row_no, "check", "WARN",
                        f"{cs!r} 不是 $. 开头的 jsonpath（没有 $ 只有 . 也算错）")

    # ---- 9. sql_check ----
    sql = case.get("sql_check")
    if sql:
        s = str(sql).strip()
        low = s.lower()
        if not low.startswith(("select", "show", "with")):
            # with = 递归 CTE（2026-12-13 新增，用于生成连续日期序列做数组比对），
            # 它仍然是纯查询，不改数据。
            rep.add(row_no, "sql_check", "ERROR",
                    f"不是查询语句（{s[:40]!r}）→ 断言用的 SQL 不能改数据")
        for pat in SQL_TYPO:
            if re.search(pat, low):
                rep.add(row_no, "sql_check", "ERROR",
                        f"疑似拼写错 {pat} → 实测过 from 打成 form 会报 "
                        f"syntax error near '<表名>'（错误位置就卡在表名上）")
                break
        if "select" in low and " from " not in low and not low.startswith("select 1"):
            rep.add(row_no, "sql_check", "ERROR",
                    f"select 但找不到 from → 原文 {s[:60]!r}")
        if case.get("sql_expected") in (None, ""):
            rep.add(row_no, "sql_check", "WARN", "写了 sql_check 但 sql_expected 为空，等于只判«查得到»")

    # ---- 10. pre_sql ----
    pre = case.get("pre_sql")
    if pre:
        for stmt in str(pre).split(";;"):
            st = stmt.strip()
            if not st:
                continue
            if not st.lower().startswith(("delete", "update", "insert", "truncate")):
                rep.add(row_no, "pre_sql", "WARN",
                        f"语句不以 delete/update/insert 开头：{st[:40]!r}（复位可能静默失败，第二次跑就红）")

    # ---- 11. role ----
    # 空 role 不一定是错：批A 就是「匿名访问」用例，本来就该空。
    # 只在「预期不是 401/403、路径也不是登录类」时提示，避免刷屏误报。
    role = case.get("role")
    if role in (None, ""):
        exp = str(case.get("expected") or "")
        p = str(case.get("path") or "")
        if exp not in ("401", "403") and not p.startswith(("/login", "/logout", "/captcha", "/session")):
            rep.add(row_no, "role", "WARN",
                    f"为空且预期是 {exp or '(空)'} → 需要登录态的接口会 401，检查是否漏填角色")


def _run_sheet(sheet_name, cases, show_all):
    """检查单个批次，返回 (阻断数, 提示数)。ALL 模式按批次循环调用。"""
    # 字段拼错（methodd / expect）会让该字段永远为 None、检查全部失效，先拦住
    all_keys = set()
    for c in cases:
        if isinstance(c, dict):
            all_keys |= set(c.keys())
    unknown = sorted(k for k in all_keys if k not in KEYS)
    if unknown:
        print(f"[FATAL] {sheet_name} 有未知字段 {unknown} → 合法字段：{KEYS}")
        return 1, 0
    # pre_sql 不是所有批次都有（批A/B/D 没有）。缺了不阻断，但要说清后果：
    # 没有 pre_sql 的用例无法把被测记录复位，重复跑会受前序数据影响 —— 这正是
    # 「连跑两次都绿」做不到的原因。
    if "pre_sql" not in all_keys:
        print(f"[WARN] {sheet_name} 没有 pre_sql → 用例不能自复位，"
              f"只绿一次不代表可重复跑")

    exec_rows = [c for c in cases if isinstance(c, dict) and c.get("is_true") is True]

    rep = Report(sheet_name, len(exec_rows), len(cases))
    seen_ids = {}
    for i, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            rep.add(i, "?", "ERROR", f"第 {i} 条不是字典 → YAML 缩进或 - 位置写错了")
            continue
        if show_all or case.get("is_true") is True:
            _check_row(case, rep, i)
        elif not isinstance(case.get("is_true"), bool):
            # 非布尔（如字符串 "true"）会被静默跳过、收集 0 条；不打开 --all 也必须报出来
            rep.add(i, "is_true", "ERROR",
                    f"不是真布尔（实际 {type(case.get('is_true')).__name__}: "
                    f"{case.get('is_true')!r}）→ 会被静默跳过；写 true 不要加引号")
        cid = case.get("id")
        if cid:
            seen_ids.setdefault(str(cid), []).append(i)
    for cid, where in seen_ids.items():
        if len(where) > 1:
            rep.add(where[0], "id", "ERROR", f"编号重复 {cid!r}，出现在第 {where} 条")

    # ---------- 输出 ----------
    print("=" * 78)
    print(f"预检：{sheet_name}   执行用例 {len(exec_rows)} / 全部用例 {len(cases)}"
          f"{'  （含留位行 --all）' if show_all else ''}")
    print("=" * 78)
    if not rep.items:
        print("无问题。可以跑 pytest。")
        return 0, 0

    for row_no, key, level, msg in sorted(rep.items, key=lambda x: (x[0], x[2] != "ERROR")):
        print(f"[#{row_no}][{key}][{level}] {msg}")

    err = rep.count("ERROR")
    warn = rep.count("WARN")
    print("-" * 78)
    print(f"合计 {err} 处阻断 / {warn} 处提示。"
          f"{'先改阻断项再跑 pytest。' if err else '阻断项为 0，可跑 pytest（提示项建议顺手改）'}")
    return err, warn


def main():
    sheet_name = os.getenv("WORKSHEET", "")
    if not sheet_name:
        print("请指定批次：WORKSHEET=批F_温控回归 python utils/precheck.py")
        print("      全量：WORKSHEET=ALL python utils/precheck.py")
        return 2

    show_all = "--all" in sys.argv
    sheets = load_all()
    if not sheets:
        print(f"[FATAL] {os.path.join(_ROOT, 'data', 'cases')} 下没有 yml 用例文件")
        return 1

    # 全量预检：与 excel_util 用同一份执行顺序，避免「预检顺序」和「跑的顺序」不一致
    if sheet_name.strip().upper() == "ALL":
        names = ordered_names(sheets)
        total_err = total_warn = 0
        for n in names:
            e, w = _run_sheet(n, sheets[n], show_all)
            total_err += e
            total_warn += w
        print("=" * 78)
        print(f"全量汇总：{len(names)} 个批次，"
              f"合计 {total_err} 处阻断 / {total_warn} 处提示")
        print("=" * 78)
        return 1 if total_err else 0

    if sheet_name not in sheets:
        print(f"[FATAL] 没有批次 {sheet_name!r}，现有：{ordered_names(sheets)}")
        return 1

    err, _ = _run_sheet(sheet_name, sheets[sheet_name], show_all)
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())
