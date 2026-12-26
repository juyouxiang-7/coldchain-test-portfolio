"""dispatcher1 权限矩阵复核（对齐 script/manual_perm_recheck.py 已执行结论）：
有 biz:write 无 system:manage —— 业务写端点 200、系统管理端点 403；UI 写按钮可用、系统页遮罩。"""
import uuid

from config import LOGIN_PASSWORD
from pages.api import ApiSession
from pages.backend import AuditPage, GoodsPage, LoginPage, UserPage
from utils import queries as Q
from utils.seed import cleanup_goods_by_no


def test_dispatcher_biz_write_allowed_system_manage_denied(fresh_page):
    d = ApiSession().login_backend("dispatcher1", LOGIN_PASSWORD)
    goods_no = f"PWPERM-{uuid.uuid4().hex[:7].upper()}"
    deny_user = f"pwdeny{uuid.uuid4().hex[:6]}"
    deny_role = f"PWDENY{uuid.uuid4().hex[:6]}"
    try:
        # ---- API 面：biz:write 放行 ----
        r = d.post("/goods/add", {"goodsNo": goods_no, "goodsName": "PW调度权限探针",
                                  "goodsCategory": "水果", "supplierId": 1,
                                  "standardTemp": 5, "unit": "箱", "price": 1, "status": 1})
        assert r.code == 200, f"dispatcher1 有 biz:write，新增货物应放行: {r}"
        assert Q.count_goods_by_no(goods_no)["c"] == 1, \
            "调度员新增货物未落库"

        # ---- API 面：system:manage 拒绝（403「权限不足」） ----
        r = d.post("/user/add", {"username": deny_user, "password": "Pwtest@1234",
                                 "realName": "越权用户", "roleId": 3})
        assert r.code == 403 and "权限不足" in r.msg, f"无 system:manage 建用户应 403: {r}"
        r = d.post("/role/add", {"roleName": "PW越权角色", "roleCode": deny_role,
                                 "permissionIds": []})
        assert r.code == 403 and "权限不足" in r.msg, f"无 system:manage 建角色应 403: {r}"
        r = d.get("/audit/list")
        assert r.code == 403, f"无 system:manage 读审计列表应 403: {r}"
        r = d.get("/recycle/list?type=goods")
        assert r.code == 403, f"无 system:manage 读回收站应 403: {r}"
        assert Q.count_user_by_username(deny_user)["c"] == 0, \
            "被拒后用户不应落库"
        assert Q.count_role_by_code(deny_role)["c"] == 0, \
            "被拒后角色不应落库"

        # ---- UI 面：写按钮可用；系统管理页整页遮罩 ----
        page = fresh_page(label="dispatcher")
        LoginPage(page).set_timeout(10000).login("dispatcher1", LOGIN_PASSWORD)
        GoodsPage(page).open().expect_write_allowed()
        UserPage(page).open_expect_denied()
        AuditPage(page).open_expect_denied()
    finally:
        cleanup_goods_by_no(goods_no)
