import uuid

from config import LOGIN_USERNAME
from pages.backend import AuditPage, RolePage, UserPage

from utils import queries as Q
from utils.seed import cleanup_role_by_code, cleanup_sys_user

def test_user_create_search_edit_delete(admin_page):
    username = "pwuser" + uuid.uuid4().hex[:8]
    real_name = "PW用户"
    try:
        up = UserPage(admin_page).open()
        up.add(username, real_name, "PwTest@1234", role_value="3",
               email="pw@test.com", phone="13800002222")
        row = Q.user_profile(username)
        assert row and row["real_name"] == real_name and row["role_id"] == 3, \
            f"用户未按表单落库: {row}"
        assert row["status"] == 1 and row["email"] == "pw@test.com", f"状态/邮箱落库不符: {row}"

        up.search(username)
        up.expect_card_visible(username)

        up.edit(username, "PW用户改")
        row2 = Q.user_real_name_by_username(username)
        assert row2["real_name"] == "PW用户改", f"编辑未落库: {row2}"

        up.delete(username)
        assert Q.user_id_by_username(username) is None, \
            "删除后用户仍存在"
    finally:
        cleanup_sys_user(username)

def test_user_weak_password_and_duplicate_name(admin_page):
    username = "pwweak" + uuid.uuid4().hex[:8]
    try:
        up = UserPage(admin_page).open()
        up.submit_weak_password("密码需至少8位")
        assert Q.user_id_by_username('pwweak') is None, \
            "弱密码用户被写入"

        body = up.submit_expect_reject(LOGIN_USERNAME, "PW重复用户", "PwTest@1234")
        assert body.get("code") == 409 and "用户名已存在" in (body.get("msg") or ""), \
            f"重复用户名应 409 拒绝: {body}"
        up.expect_toast("用户名已存在")
        up.close_modal()
        assert Q.count_user_by_username(LOGIN_USERNAME)["c"] == 1, "重复提交产生了同名用户"
    finally:
        cleanup_sys_user(username)

def test_user_delete_self_blocked(admin_page):
    up = UserPage(admin_page).open()
    body = up.delete(LOGIN_USERNAME, expect_ok=False)
    assert body.get("code") == 400 and "不能删除当前登录账号" in (body.get("msg") or ""), \
        f"应拦截删除当前登录账号: {body}"
    up.expect_toast("不能删除当前登录账号")
    up.expect_card_visible(LOGIN_USERNAME)
    assert Q.user_id_by_username(LOGIN_USERNAME), "当前账号被误删"

def test_role_create_edit_delete(admin_page):
    suffix = uuid.uuid4().hex[:6].upper()
    name = f"PW角色-{suffix}"
    code = f"PWROLE_{suffix}"
    new_desc = "PW改后的角色描述"
    try:
        rp = RolePage(admin_page).open()
        rp.create(name, description="PW冒烟角色", code=code, perm_codes=("biz:write",))
        role = Q.role_by_code(code)
        assert role and role["role_name"] == name and role["remark"] == "PW冒烟角色", \
            f"角色未落库: {role}"
        perms = Q.role_permission_codes(role['id'])
        assert [x["c"] for x in perms] == ["biz:write"], f"角色权限未落库: {perms}"
        rp.expect_card_visible(name, "biz:write")

        rp.edit(name, new_desc=new_desc, enable_perm="system:manage")
        role2 = Q.role_remark_by_id(role['id'])
        assert role2["remark"] == new_desc, f"角色描述修改未落库: {role2}"
        perms2 = Q.role_permission_codes(role['id'])
        codes2 = {x["c"] for x in perms2}
        assert codes2 == {"biz:write", "system:manage"}, f"角色权限修改未落库: {codes2}"

        body = rp.delete(name)
        assert body.get("code") == 200, f"删除角色失败: {body}"
        rp.expect_toast("删除成功")
        rp.expect_card_absent(name)
        assert Q.role_id_by_id(role['id']) is None, "删除后角色仍存在"
    finally:
        cleanup_role_by_code(code)

def test_role_system_and_in_use_delete_guards(admin_page):
    rp = RolePage(admin_page).open()
    rp.expect_system_role_readonly("超级管理员")

    in_use = Q.dispatcher_role()
    assert in_use, "缺少物流调度员种子角色"
    before = Q.count_role_perm_by_role_id(in_use['id'])["c"]
    assert before > 0, "物流调度员应配置权限种子"
    body = rp.delete(in_use["role_name"])
    assert body.get("code") == 400 and "该角色已被用户使用" in (body.get("msg") or ""), \
        f"在用角色应拒绝删除: {body}"
    rp.expect_toast("该角色已被用户使用")
    rp.expect_card_visible(in_use["role_name"])
    assert Q.count_role_perm_by_role_id(in_use['id'])["c"] == before, "删除被拒后角色权限不应被清空"

def test_viewer_cannot_open_system_pages(viewer_page):
    UserPage(viewer_page).open_expect_denied()
    RolePage(viewer_page).open_expect_denied()
    AuditPage(viewer_page).open_expect_denied()
