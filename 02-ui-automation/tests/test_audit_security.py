"""审计/脱敏与接口显式错误：写操作记审计、敏感字段打码、只读角色范围、405/400 JSON、直连 URL 可读。"""
import json
import uuid

from config import (LOGIN_PASSWORD, LOGIN_USERNAME, VIEWER_PASSWORD,
                    VIEWER_USERNAME)
from pages.api import ApiSession
from pages.backend import GoodsPage
"""审计/脱敏与接口显式错误：写操作记审计、敏感字段打码、只读角色范围、405/400 JSON、直连 URL 可读。"""

from utils import queries as Q
from utils.seed import cleanup_sys_user
from utils import seed as S

def test_write_audit_mask_and_readonly_scope():
    admin = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    username = f"pwaudit_{uuid.uuid4().hex[:8]}"
    pwd = "PwAudit@2026"
    try:
        # 基线：登录/登出类审计条数
        login_before = Q.count_auth_audit_logs()["c"]

        # 写操作（新增用户）→ 审计 +1，末条 endpoint 准确
        cnt_before = Q.count_audit_logs()["c"]
        r = admin.post("/user/add", {"username": username, "password": pwd,
                                     "realName": "审计脱敏验证", "roleId": 3, "status": 1})
        assert r.code == 200, f"新增用户失败: {r}"
        cnt_after = Q.count_audit_logs()["c"]
        last = Q.latest_audit_log()
        assert cnt_after == cnt_before + 1, f"一次写操作应只记一条审计: {cnt_before}->{cnt_after}"
        assert last["endpoint"] == "/user/add", f"审计 endpoint 不符: {last}"
        assert last["operator"] and str(last["operator"]).lower() == LOGIN_USERNAME.lower(), \
            f"审计 operator 不符: {last}"

        # 密码在审计摘要中打码、不出现明文
        digest = last["params_digest"] or ""
        assert "***" in digest and pwd not in digest, f"审计摘要未脱敏: {digest}"
        audit_body = json.dumps(admin.get("/audit/list").body, ensure_ascii=False)
        assert pwd not in audit_body, "审计列表接口泄露明文密码"

        # 用户详情密码字段脱敏/为空
        uid = Q.user_id_by_username(username)["id"]
        detail = admin.get(f"/user/get/{uid}")
        assert detail.code == 200, f"用户详情失败: {detail}"
        assert pwd not in json.dumps(detail.body, ensure_ascii=False), "用户详情泄露明文密码"
        assert (detail.data or {}).get("password") in (None, "", "***"), \
            f"用户详情 password 字段未脱敏: {detail.data}"

        # 登录/登出不记写审计
        s = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
        s.post("/api/logout")
        login_after = Q.count_auth_audit_logs()["c"]
        assert login_after == login_before, f"登录/登出产生了审计: {login_before}->{login_after}"

        # 只读角色（viewer1）：回收站列表与用户详情 403，普通读接口 200
        viewer = ApiSession().login_backend(VIEWER_USERNAME, VIEWER_PASSWORD)
        assert viewer.get("/recycle/list", params={"type": "goods"}).code == 403, \
            "viewer 不应可读回收站列表"
        assert viewer.get("/user/get/1").code == 403, "viewer 不应可读用户详情"
        assert viewer.get("/goods/list").code == 200, "只读角色读商品列表应允许"
        assert admin.get("/recycle/list", params={"type": "goods"}).code == 200, \
            "admin 读取回收站不应被误拦"
    finally:
        cleanup_sys_user(username)
        S.delete_user_add_audit_logs(f'%{username}%')

def test_explicit_error_json_and_viewer_direct_url_read(viewer_page):
    admin = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    # Method 不匹配 → 业务码 405 + 明确 msg（不是 500/白页）
    r = admin.post("/goods/list")
    assert r.code == 405 and r.msg, f"Method 不匹配应显式 405: {r}"
    assert "500" not in r.msg, f"405 文案不应兜成系统错误: {r}"
    # 非法 JSON 请求体 → 400 + 明确 msg
    r = admin.post_raw("/goods/add", "not-json")
    assert r.code == 400 and r.msg, f"非法 JSON 应显式 400: {r}"
    assert "JSON" in r.msg, f"400 文案应说明 JSON 格式: {r}"

    # 只读角色直连受控 URL：页面正常渲染且读到数据，写按钮仍为禁用态
    gp = GoodsPage(viewer_page).open()
    gp.expect_url_contains("goods.html")
    gp.expect_data_rows()
    gp.expect_write_denied()
