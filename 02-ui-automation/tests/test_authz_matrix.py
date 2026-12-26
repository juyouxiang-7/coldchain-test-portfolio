"""越权矩阵：H5 各角色会话、B 端会话、匿名会话互不越界；跨客户订单归属校验。"""
from config import (DRIVER_PASSWORD, DRIVER_USERNAME, LOGIN_PASSWORD,
                    LOGIN_USERNAME, SUPPLIER_PASSWORD, SUPPLIER_USERNAME)
import pytest

from pages.api import ApiSession
"""越权矩阵：H5 各角色会话、B 端会话、匿名会话互不越界；跨客户订单归属校验。"""

from utils import queries as Q
from utils.seed import cleanup_customer, register_customer, restore_goods_stock

H5_ENDPOINTS = {
    "driver": ("/m/driver/tasks", lambda s: s.driver_tasks()),
    "supplier": ("/m/supplier/goods", lambda s: s.supplier_goods()),
    "customs": ("/m/customs/declarations", lambda s: s.customs_declarations()),
    "warehouse": ("/m/warehouse/board", lambda s: s.warehouse_board()),
}

def _driver_session():
    return ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)

def _supplier_session():
    return ApiSession().login_h5("supplier", SUPPLIER_USERNAME, SUPPLIER_PASSWORD)

def _staff_session():
    return ApiSession().login_h5("customs", LOGIN_USERNAME, LOGIN_PASSWORD)

def _assert_forbidden(resp, label):
    assert resp.status == 403 and resp.code == 403, \
        f"{label} 应 403（已登录但角色不符）: {resp}"
    assert "无权访问" in resp.msg, f"{label} 403 文案不明确: {resp}"

def _assert_unauthenticated(resp, label):
    assert resp.status == 401 and resp.code == 401, f"{label} 应 401: {resp}"

def test_anonymous_cannot_access_any_protected_api():
    anon = ApiSession()
    for name, (path, call) in H5_ENDPOINTS.items():
        _assert_unauthenticated(call(anon), f"匿名访问 {path}")
    _assert_unauthenticated(anon.list_orders(), "匿名访问 /c/order/list")
    _assert_unauthenticated(anon.goods_list(), "匿名访问 /goods/list")
    _assert_unauthenticated(anon.me_backend(), "匿名访问 /api/me")
    assert anon.me_h5().code == 401, f"匿名 /m/auth/me 应 401: {anon.me_h5()}"

def test_driver_cannot_cross_into_other_roles_or_backend():
    s = _driver_session()
    assert s.driver_tasks().code == 200, "司机访问自己的任务接口应放行"
    for name, (path, call) in H5_ENDPOINTS.items():
        if name == "driver":
            continue
        _assert_forbidden(call(s), f"司机访问 {path}")
    _assert_unauthenticated(s.list_orders(), "司机访问 C 端接口 /c/order/list")
    _assert_unauthenticated(s.goods_list(), "司机会话访问后台 /goods/list")

def test_customer_cannot_cross_into_staff_endpoints():
    username, password = register_customer()
    try:
        s = ApiSession().login_h5("customer", username, password)
        assert s.list_orders().code == 200, "客户访问自己的订单列表应放行"
        for name, (path, call) in H5_ENDPOINTS.items():
            _assert_forbidden(call(s), f"客户访问 {path}")
        _assert_unauthenticated(s.goods_list(), "客户会话访问后台 /goods/list")
    finally:
        cleanup_customer(username)

def test_supplier_cannot_cross_into_other_roles_or_backend():
    s = _supplier_session()
    assert s.supplier_goods().code == 200, "供应商访问自己的商品接口应放行"
    for name, (path, call) in H5_ENDPOINTS.items():
        if name == "supplier":
            continue
        _assert_forbidden(call(s), f"供应商访问 {path}")
    _assert_unauthenticated(s.goods_list(), "供应商会话访问后台 /goods/list")
    _assert_unauthenticated(s.list_orders(), "供应商访问 C 端接口 /c/order/list")

def test_customs_staff_scope_is_customs_and_warehouse_only():
    s = _staff_session()
    assert s.customs_declarations().code == 200, "通关专员访问报关单应放行"
    assert s.warehouse_board().code == 200, "通关专员(内部员工)访问仓库看板应放行"
    _assert_forbidden(s.driver_tasks(), "通关专员访问司机接口")
    _assert_forbidden(s.supplier_goods(), "通关专员访问供应商接口")
    _assert_unauthenticated(s.me_backend(), "通关专员会话访问后台 /api/me（未建 B 端 loginUser）")

def test_backend_admin_session_cannot_access_h5_endpoints():
    s = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    assert s.goods_list().code == 200, "后台管理员访问后台接口应放行"
    for name, (path, call) in H5_ENDPOINTS.items():
        resp = call(s)
        # B 端与 H5 双轨隔离：loginUser 不计入 H5 已登录，应 401 引导去 H5 登录页
        _assert_unauthenticated(resp, f"B 端会话访问 {path}")

def test_h5_logout_revokes_all_role_access():
    s = _driver_session()
    assert s.driver_tasks().code == 200
    assert s.logout_h5().code == 200
    _assert_unauthenticated(s.driver_tasks(), "退出后访问司机任务")
    assert s.me_h5().code == 401, f"退出后 /m/auth/me 应 401: {s.me_h5()}"

def test_switching_h5_role_does_not_keep_previous_identity():
    """同一会话先登司机再登客户，旧司机身份应失效（旧 loginDriver 不应残留）"""
    username, password = register_customer()
    try:
        s = _driver_session()
        assert s.driver_tasks().code == 200
        s.login_h5("customer", username, password)
        assert s.me_h5().data.get("role") == "customer", f"当前身份应已切为客户: {s.me_h5()}"
        resp = s.driver_tasks()
        assert resp.status == 403 or resp.status == 401, \
            f"切到客户后仍能用残留司机身份读任务（会话身份未互斥）: {resp}"
    finally:
        cleanup_customer(username)

def test_customer_cannot_operate_another_customers_order():
    goods = Q.sale_goods_brief()
    assert goods, "缺少有库存的在售商品"
    a_user, a_pwd = register_customer()
    b_user, b_pwd = register_customer()
    try:
        a = ApiSession().login_h5("customer", a_user, a_pwd)
        b = ApiSession().login_h5("customer", b_user, b_pwd)
        created = a.create_order(goods["id"], 1, 1)
        assert created.code == 200, f"下单失败: {created}"
        order_id = created.data["id"]
        for label, resp in (
                ("支付", b.pay_order(order_id)),
                ("取消", b.cancel_order(order_id)),
                ("收货", b.receive_order(order_id)),
        ):
            assert resp.code == 403 and "无权操作该订单" in resp.msg, \
                f"他人订单{label}应 403: {resp}"
        row = Q.order_status_payment_by_id(order_id)
        assert row["order_status"] == 0 and row["payment_status"] == 0, \
            f"越权操作改动了订单状态: {row}"
    finally:
        cur = Q.goods_stock_by_id(goods['id'])["stock"]
        if cur < goods["stock"]:
            restore_goods_stock(goods["id"], goods["stock"] - cur)
        cleanup_customer(a_user)
        cleanup_customer(b_user)
