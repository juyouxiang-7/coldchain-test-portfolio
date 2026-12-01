# -*- coding: utf-8 -*-
"""会话管理：三角色 requests.Session，登录后自动携带 Session Cookie。

本项目是 Session 认证（不是 Bearer token），所以用 requests.Session
对象自动管理 Cookie；Excel 里 role 列选择用哪个角色的会话发请求。
"""
import requests
from config.config import BASE_URL, USERS
from utils.log_util import get_logger

log = get_logger("session_mgr")

_sessions = {}


def get_session(role="admin"):
    """按角色取（惰性创建）已登录会话；重复调用复用同一会话。"""
    if role in _sessions:
        return _sessions[role]
    user = USERS.get(role)
    if user is None:
        raise ValueError(f"未知角色: {role}（可选 admin/dispatcher/viewer）")
    s = requests.Session()
    resp = s.post(f"{BASE_URL}/api/login",
                  json={"username": user["username"], "password": user["password"]},
                  timeout=15)
    body = resp.json()
    assert body.get("code") == 200, f"{role} 登录失败: {body}"
    _sessions[role] = s
    log.info(f"{role}({user['username']}) 登录成功，会话已建立")
    return s


def reset_sessions():
    """清空全部会话（用于登出/过期类用例后重置）。"""
    _sessions.clear()
    log.info("会话已全部重置")
