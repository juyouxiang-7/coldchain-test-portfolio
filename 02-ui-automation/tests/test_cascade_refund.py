"""级联与退款：已支付订单供应商拒单（退款+任务作废+库存归还）、未支付超时自动关单归还库存。"""
import time
import uuid

from config import (LOGIN_PASSWORD, LOGIN_USERNAME, SUPPLIER_PASSWORD,
                    SUPPLIER_USERNAME)
from pages.api import ApiSession
from pages.h5 import H5LoginPage, H5SupplierPage
"""级联与退款：已支付订单供应商拒单（退款+任务作废+库存归还）、未支付超时自动关单归还库存。"""

from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_order_chain,
                        register_customer)
from utils import seed as S

def test_supplier_reject_paid_order_refunds_and_cancels_task(h5_page):
    """BUG-75/76：已支付订单拒单 → 退款(2)+订单取消(4)+任务作废(3)+库存精确归还"""
    admin = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    goods = Q.supplier_goods_stock()
    assert goods, "缺少 supplier1 名下有库存商品"
    username, password = register_customer()
    cust = ApiSession().login_customer(username, password)
    order_no = None
    base_stock = goods["stock"]
    try:
        r = cust.create_order(goods["id"], 1, 3)
        assert r.code == 200, f"C 端下单失败: {r}"
        order_no, oid = r.data["orderNo"], r.data["id"]
        assert Q.goods_stock_by_id(goods['id'])["stock"] == base_stock - 3, \
            "下单后库存未扣减"
        assert cust.pay_order(oid).code == 200, "支付失败"
        r = admin.put("/purchase/update", {"id": oid, "orderStatus": 1})
        assert r.code == 200, f"确认订单失败: {r}"
        task = Q.task_id_status_by_order_no(order_no)
        assert task, "确认订单未生成关联任务"

        H5LoginPage(h5_page).open().login_staff(
            "供应商", SUPPLIER_USERNAME, SUPPLIER_PASSWORD, "supplier.html")
        sup = H5SupplierPage(h5_page).expect_loaded().switch_orders()
        sup.reject_order(order_no, "PW冒烟-拒单退款回归")

        order = Q.order_status_payment_remark(oid)
        t = Q.task_status_remark_by_id(task['id'])
        stock = Q.goods_stock_by_id(goods['id'])["stock"]
        assert order["order_status"] == 4, f"拒单后订单应为已取消(4): {order}"
        assert order["payment_status"] == 2, f"已支付订单拒单后应退款(2): {order}"
        assert t["task_status"] == 3, f"关联任务应作废(3): {t}"
        assert ("取消" in (t["remark"] or "") or "联动" in (t["remark"] or "")), \
            f"任务作废备注应含取消联动: {t}"
        assert stock == base_stock, f"拒单后库存应精确归还: {stock} vs {base_stock}"
    finally:
        if order_no:
            # 拒单已归还库存，清理时不再二次归还
            cleanup_order_chain(order_no, restore_stock=False)
        cleanup_customer(username)

def test_unpaid_order_timeout_auto_cancel_restores_stock():
    """BUG-77：未支付超时（15 分钟）订单由调度器自动关单(4)并精确归还库存，不产生退款"""
    goods = Q.supplier_goods_stock()
    assert goods, "缺少 supplier1 名下有库存商品"
    username, password = register_customer()
    cust = ApiSession().login_customer(username, password)
    order_no = None
    base_stock = goods["stock"]
    try:
        r = cust.create_order(goods["id"], 1, 2)
        assert r.code == 200, f"C 端下单失败: {r}"
        order_no, oid = r.data["orderNo"], r.data["id"]
        assert Q.goods_stock_by_id(goods['id'])["stock"] == base_stock - 2, \
            "下单后库存未扣减"
        # 把下单时间拨到 20 分钟前，等待每分钟扫描的超时调度器（最多 80s）
        S.backdate_order_time(oid)
        deadline = time.time() + 80
        row = None
        while time.time() < deadline:
            row = Q.order_status_payment_by_id(oid)
            if row and row["order_status"] == 4:
                break
            time.sleep(2)
        assert row and row["order_status"] == 4, f"超时订单未被自动关单: {row}"
        assert row["payment_status"] == 0, f"未支付订单不应改成退款: {row}"
        stock = Q.goods_stock_by_id(goods['id'])["stock"]
        assert stock == base_stock, f"超时关单后库存应精确归还: {stock} vs {base_stock}"
    finally:
        if order_no:
            cleanup_order_chain(order_no, restore_stock=False)
        cleanup_customer(username)
