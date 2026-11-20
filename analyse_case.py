# -*- coding: utf-8 -*-
"""解析用例行并组装请求（适配 jkzdh 架构，增加 role 会话选择）。"""
import allure
import requests
from jinja2 import Template
from config.config import BASE_URL
from testcases import g_variable
from utils.log_util import get_logger
from session_mgr import get_session

log = get_logger("analyse_case")


@allure.step("1.解析请求数据并重新组装")
def analyse_case(case):
    case = eval(Template(str(case)).render(g_variable))

    method = case["method"]
    url = BASE_URL + case["path"]

    headers_str = case.get("headers")
    headers = eval(headers_str) if headers_str else None
    params_str = case.get("params")
    params = eval(params_str) if params_str else None
    data_str = case.get("data")
    data = eval(data_str) if data_str else None
    json_str = case.get("json")
    # raw: 前缀 → 原始报文走 data=，构造非法 JSON（requests 不会重新序列化）
    if json_str and str(json_str).startswith("raw:"):
        data = str(json_str)[4:]
        json = None
    else:
        json = eval(json_str) if json_str else None
    files_str = case.get("files")
    files = eval(files_str) if files_str else None

    # role 列：选哪个角色的已登录会话（admin/dispatcher/viewer），空则匿名裸发
    role = (case.get("role") or "").strip()
    session = get_session(role) if role else requests.Session()

    request_data = {
        "method": method,
        "url": url,
        "headers": headers,
        "params": params,
        "data": data,
        "json": json,
        "files": files,
    }
    log.info(f"[{role or '匿名'}] 请求数据: {request_data}")
    return request_data, session, case
