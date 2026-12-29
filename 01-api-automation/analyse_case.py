# -*- coding: utf-8 -*-
"""解析用例行并组装请求（适配 jkzdh 架构，增加 role 会话选择）。"""
import allure
import requests
from jinja2 import Template
from config.config import BASE_URL, DEMO_PASSWORD
from testcases import g_variable
from utils.log_util import get_logger
from session_mgr import get_session

log = get_logger("analyse_case")

# 用例（data/cases/*.yml）里不写死演示口令，用这个占位符，运行时从这里替换成配置值。
# 原因：YAML 是明文入库，口令写死会进 git 历史；用占位符换环境只改配置、不动用例。
DEMO_MARK = "__DEMO_PASSWORD__"


def _inject_demo_password(obj):
    """递归把占位符替换成配置里的演示口令（config.DEMO_PASSWORD / 环境变量）。"""
    if isinstance(obj, str):
        return obj.replace(DEMO_MARK, DEMO_PASSWORD)
    if isinstance(obj, dict):
        return {k: _inject_demo_password(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_inject_demo_password(v) for v in obj]
    return obj


def _mask(obj):
    """日志里不打印口令：键名含 password 的值一律打码。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if isinstance(v, str) and "password" in str(k).lower():
                out[k] = "***"
            else:
                out[k] = _mask(v)
        return out
    if isinstance(obj, list):
        return [_mask(v) for v in obj]
    if isinstance(obj, str):
        return obj.replace(DEMO_PASSWORD, "***") if DEMO_PASSWORD else obj
    return obj


@allure.step("1.解析请求数据并重新组装")
def analyse_case(case):
    case = eval(Template(str(case)).render(g_variable))

    # method / path 必须规范化：Excel 手填容易带前后空格与大小写混写。
    # 2026-12-13 批F 实测：method=' PUT' 会让 urllib3 在 putrequest 阶段抛
    # `Method cannot contain non-token characters ' PUT'`，栈很深、报错不指向表格。
    method = str(case["method"]).strip().upper()
    url = BASE_URL + str(case["path"]).strip()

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

    headers = _inject_demo_password(headers)
    params = _inject_demo_password(params)
    data = _inject_demo_password(data)
    json = _inject_demo_password(json)
    files = _inject_demo_password(files)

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
    log.info(f"[{role or '匿名'}] 请求数据: {_mask(request_data)}")
    return request_data, session, case
