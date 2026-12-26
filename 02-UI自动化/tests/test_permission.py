from config import (LOGIN_PASSWORD, LOGIN_USERNAME, VIEWER_PASSWORD,
                    VIEWER_USERNAME)
from pages.api import ApiSession
from pages.backend import GoodsPage, LoginPage, RolePage
from utils import queries as Q


def test_g1_write_buttons_disabled(viewer_page):
    GoodsPage(viewer_page).open().expect_write_denied()


def test_g4_role_permission_change_effective_after_relogin(fresh_page, admin_page):
    """g4 角色权限变更 → 重新登录后生效：只读角色加 biz:write 后写按钮解锁，用后恢复原权限集"""
    role = Q.user_role(VIEWER_USERNAME)
    assert role and role.get("role_id"), f"viewer 账号或角色不存在: {role}"
    role_id = role["role_id"]
    orig_ids = [x["permission_id"] for x in Q.role_permission_ids(role_id)]
    orig_codes = {x["c"] for x in Q.role_permission_codes(role_id)}
    assert "biz:write" not in orig_codes, f"基线漂移：只读角色不应已有 biz:write: {orig_codes}"

    try:
        # 变更前：重新登录 viewer，/api/me 无 biz:write，goods 页写按钮禁用
        vpage = fresh_page(label="viewer-before")
        vlogin = LoginPage(vpage).set_timeout(10000)
        vlogin.login(VIEWER_USERNAME, VIEWER_PASSWORD)
        me0 = vlogin.me()
        assert me0.get("code") == 200, f"/api/me 失败: {me0}"
        assert "biz:write" not in (me0.get("data") or {}).get("permissions", []), \
            f"变更前不应有 biz:write: {me0}"
        GoodsPage(vpage).open().expect_write_denied()

        # admin 在角色页 UI 给该角色勾上 biz:write 并保存
        RolePage(admin_page).open().edit(role["role_name"], enable_perm="biz:write")
        codes = {x["c"] for x in Q.role_permission_codes(role_id)}
        assert codes == orig_codes | {"biz:write"}, f"角色权限未按预期落库: {codes}"

        # viewer 重新登录（全新会话）：/api/me 含 biz:write，goods 页写按钮可用
        vpage = fresh_page(label="viewer-after")
        vlogin = LoginPage(vpage).set_timeout(10000)
        vlogin.login(VIEWER_USERNAME, VIEWER_PASSWORD)
        me1 = vlogin.me()
        assert me1.get("code") == 200 and "biz:write" in \
            (me1.get("data") or {}).get("permissions", []), \
            f"重新登录后权限未生效: role_id={role_id} me={me1}"
        GoodsPage(vpage).open().expect_write_allowed()
    finally:
        # 恢复该角色原有权限集合（不是无条件清空）
        r = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD).put(
            "/role/update", {"id": role_id, "roleName": role["role_name"],
                             "roleCode": role["role_code"], "permissionIds": orig_ids})
        assert r.code == 200, f"恢复角色权限失败: {r}"
        restored = sorted(x["permission_id"] for x in Q.role_permission_ids(role_id))
        assert restored == sorted(orig_ids), f"角色权限未恢复原集合: {restored} != {orig_ids}"


def test_g6_forbidden_write_message(viewer_page):
    goods = GoodsPage(viewer_page).open()
    payload = {"goodsNo": "PWSEED-G6", "goodsName": "x", "supplierId": 1,
               "standardTemp": 4, "stock": 1, "price": 1}
    body = goods.api_add(payload)
    assert body.get("code") == 403, f"应 403: {body}"
    assert "权限不足" in (body.get("msg") or ""), f"提示不明确: {body}"


def test_g5_expired_session_redirects_login(viewer_page):
    goods = GoodsPage(viewer_page).open()
    body = goods.expire_and_fetch_list()
    assert body.get("code") == 401, f"应 401: {body}"
    assert "系统繁忙" not in (body.get("msg") or ""), f"不应兜成 500: {body}"
