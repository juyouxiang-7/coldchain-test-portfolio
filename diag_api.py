# -*- coding: utf-8 -*-
"""临时诊断：按用例顺序重放当前批次，打印每条请求的真实响应码与 msg。

用途：定位批C/批E失败的真因（框架 test_cases.py 直接 session.request，响应不进日志）。
不改动任何被测代码，只在需要时手工跑。
用法：WORKSHEET=批C_P0场景 python diag_api.py
"""
import os

from analyse_case import analyse_case
from extractor import get_json, get_sql
from send_request import send_jdbc_execute
from testcases import g_variable
from utils.excel_util import get_excel

only_fail = os.getenv("ONLY_FAIL", "0") == "1"
data = get_excel()
print("sheet:", os.getenv("WORKSHEET", "批D_全量API"), "cases:", len(data))

for case in data:
    request_data, session, rendered = analyse_case(case)
    if rendered.get("pre_sql"):
        send_jdbc_execute([x for x in rendered["pre_sql"].split(";;") if x.strip()])
    request_data.setdefault("timeout", 15)
    try:
        res = session.request(**request_data)
    except Exception as e:  # noqa: BLE001
        print("%-16s EXC %s" % (case.get("id"), e))
        continue
    try:
        body = res.json()
    except Exception:  # noqa: BLE001
        body = {}
    code = body.get("code")
    msg = str(body.get("msg") or "")[:50]
    exp = case.get("expected")
    bad = str(code) != str(exp)
    if (not only_fail) or bad:
        print("%-16s %-6s %-30s http=%-3s code=%-4s exp=%-4s %s %s"
              % (case.get("id"), request_data["method"],
                 request_data["url"].replace("http://localhost:8084", ""),
                 res.status_code, code, exp, "FAIL" if bad else "ok", msg))
    # 保持与正式用例一致的变量提取顺序，否则后续 {{TASKID}} 等会错位
    get_json(rendered, g_variable, res)
    get_sql(rendered, g_variable)
