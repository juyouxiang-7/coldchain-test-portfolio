"""端到端（全 UI）：C 端下单+支付 → 后台确认订单 → 供应商 H5 拒单 →
订单取消(4)/退款(2)/任务作废(3)/库存精确归还。"""
import pytest

from config import SUPPLIER_PASSWORD, SUPPLIER_USERNAME
from pages.backend import PurchasePage
from pages.h5 import (H5IndexPage, H5LoginPage, H5OrderDetailPage,
                      H5SupplierPage)
from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_order_chain,
                        register_customer)


@pytest.mark.e2e
def test_purchase_reject_refund_ui_chain(admin_page, h5_pages):
    goods = Q.supplier1_on_sale_goods()
    assert goods, "缺少 supplier1 名下有库存的在售商品"
    base_stock = goods["stock"]
    username, password = register_customer()
    order_no = None
    order_id = None
    try:
        # 1. C 端 H5：登录 → 下单 → 订单详情支付
        cust_page = h5_pages()
        H5LoginPage(cust_page).open().login_customer(username, password)
        H5IndexPage(cust_page).submit_order(goods["goods_name"], qty=2)
        order = Q.latest_customer_order_brief(username)
        assert order and order["order_status"] == 0, f"新订单应为待确认: {order}"
        order_no, order_id = order["order_no"], order["id"]

        H5OrderDetailPage(cust_page).open(order_id).pay()
        assert Q.order_status_payment_remark(order_id)["payment_status"] == 1, \
            "支付后 payment_status 应为 1"
        assert Q.goods_stock_by_id(goods["id"])["stock"] == base_stock - 2, \
            "下单后库存应扣 2"

        # 2. 后台 admin：采购页确认订单 0→1（自动生成运输任务 + 待报关单）
        purchase = PurchasePage(admin_page).open()
        purchase.search(order_no)
        purchase.update_status(order_no, "已确认")
        assert Q.order_status_payment_remark(order_id)["order_status"] == 1, \
            "确认后订单状态应为 1"
        task = Q.task_by_order_no(order_no)
        assert task and task["task_status"] == 0, f"确认后应生成待执行任务: {task}"

        # 3. 供应商 H5：拒单（已支付 → 自动退款 + 订单取消 + 任务作废 + 库存归还）
        sup_page = h5_pages()
        H5LoginPage(sup_page).open().login_staff(
            "供应商", SUPPLIER_USERNAME, SUPPLIER_PASSWORD, "supplier.html")
        sup = H5SupplierPage(sup_page).expect_loaded().switch_orders()
        sup.reject_order(order_no, "PW冒烟-全UI链拒单")

        order_row = Q.order_status_payment_remark(order_id)
        task_row = Q.task_status_remark_by_id(task["id"])
        assert order_row["order_status"] == 4, f"拒单后订单应为已取消(4): {order_row}"
        assert order_row["payment_status"] == 2, f"已支付订单拒单后应退款(2): {order_row}"
        assert task_row["task_status"] == 3, f"拒单后关联任务应作废(3): {task_row}"
        assert Q.goods_stock_by_id(goods["id"])["stock"] == base_stock, \
            "拒单后库存应精确归还"
    finally:
        refunded = False
        if order_id:
            row = Q.order_status_payment_by_id(order_id)
            refunded = bool(row and row["order_status"] == 4 and row["payment_status"] == 2)
        if order_no:
            # 拒单成功时系统已归还库存，清理时不再二次归还
            cleanup_order_chain(order_no, restore_stock=not refunded)
        cleanup_customer(username)
