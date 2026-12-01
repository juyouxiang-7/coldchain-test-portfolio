# -*- coding: utf-8 -*-
"""数据驱动主测试文件（沿用 jkzdh 模式，适配 role 会话）。

每个 Sheet 是一个执行批次：config.WORKSHEET 切换。
"""
import pytest
from analyse_case import analyse_case
from asserts import http_assert, sql_assert
from extractor import get_json, get_sql
from send_request import send_http_request, send_jdbc_execute
from session_mgr import reset_sessions
from testcases import g_variable
from utils.allure_util import allure_init
from utils.excel_util import get_excel


data = get_excel()


@pytest.mark.parametrize("case", data, ids=[str(c.get("id")) for c in data])
def test_api(case):
    allure_init(case)
    # 1.解析请求数据并按角色选会话
    request_data, session, rendered = analyse_case(case)
    # 1.1 前置 SQL（用例隔离：把被测记录置到预期起始态，不依赖前序步骤副作用）
    #     多条用 ;; 分隔（同一用例常需同时复位任务状态与车辆状态）
    if rendered.get("pre_sql"):
        send_jdbc_execute([s for s in rendered["pre_sql"].split(";;") if s.strip()])
    # 2.发起请求（带角色会话 Cookie）
    request_data.setdefault("timeout", 15)
    res = session.request(**request_data)
    # 2.1 会话失效自愈：401 时重置该角色会话，下一条用例自动重新登录
    if res.status_code == 401:
        reset_sessions()
    # 3.提取变量（token 场景本项目用不到，保留机制）
    get_json(rendered, g_variable, res)
    get_sql(rendered, g_variable)
    # 4.断言
    http_assert(rendered, res)
    sql_assert(rendered, res)
