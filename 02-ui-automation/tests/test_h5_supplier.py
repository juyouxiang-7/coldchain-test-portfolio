import uuid

from config import SUPPLIER_PASSWORD, SUPPLIER_USERNAME
from pages.backend import GoodsPage
from pages.h5 import H5LoginPage, H5SupplierPage

from utils import queries as Q
from utils.seed import (cleanup_goods_by_no, cleanup_order, insert_pw_order)

def test_supplier_goods_edit_and_toggle(admin_page, h5_page):
    name = f"PW供应-{uuid.uuid4().hex[:6]}"
    goods_no = f"PWS-{uuid.uuid4().hex[:8].upper()}"
    try:
        GoodsPage(admin_page).open().create(
            name, goods_no, price=10.0, stock=20, temp=4.0,
            supplier_label="泰国尖竹汶榴莲合作社")
        g = Q.goods_pricing_by_no(goods_no)
        assert g and g["supplier_id"] == 1, f"测试商品应归属 supplier1: {g}"

        H5LoginPage(h5_page).open().login_staff(
            "供应商", SUPPLIER_USERNAME, SUPPLIER_PASSWORD, "supplier.html")
        sup = H5SupplierPage(h5_page).expect_loaded()

        sup.edit_goods(name, price=19.9, stock=35)
        g2 = Q.goods_price_stock_by_no(goods_no)
        assert float(g2["price"]) == 19.9, f"改价未落库: {g2}"
        assert g2["stock"] == 35, f"补货未落库: {g2}"

        sup.toggle_goods(name, "下架")
        assert Q.goods_status_by_no(goods_no)["status"] == 0
        sup.expect_goods_status(name, "已下架")

        sup.toggle_goods(name, "上架")
        assert Q.goods_status_by_no(goods_no)["status"] == 1
        sup.expect_goods_status(name, "上架中")
    finally:
        cleanup_goods_by_no(goods_no)

def test_supplier_accept_order(h5_page):
    order_no = f"PWS-ACC-{uuid.uuid4().hex[:6].upper()}"
    try:
        insert_pw_order(order_no, supplier_id=1, order_status=1, payment_status=0,
                        remark="PW冒烟-接单")
        H5LoginPage(h5_page).open().login_staff(
            "供应商", SUPPLIER_USERNAME, SUPPLIER_PASSWORD, "supplier.html")
        sup = H5SupplierPage(h5_page).expect_loaded().switch_orders()
        sup.accept_order(order_no)

        row = Q.order_supplier_confirm_by_no(order_no)
        assert row and row["supplier_confirm_time"] is not None, f"接单确认时间未落库: {row}"
        assert row["supplier_confirm_by"] == "supplier#1", f"接单操作人口径不符: {row}"
        assert row["order_status"] == 1, f"接单不应改变订单状态: {row}"
    finally:
        cleanup_order(order_no)

def test_supplier_reject_order(h5_page):
    order_no = f"PWS-REJ-{uuid.uuid4().hex[:6].upper()}"
    reason = "PW冒烟-农残检测不合格"
    try:
        insert_pw_order(order_no, supplier_id=1, order_status=1, payment_status=0,
                        remark="PW冒烟-拒单")
        H5LoginPage(h5_page).open().login_staff(
            "供应商", SUPPLIER_USERNAME, SUPPLIER_PASSWORD, "supplier.html")
        sup = H5SupplierPage(h5_page).expect_loaded().switch_orders()
        sup.reject_order(order_no, reason)

        row = Q.order_status_remark_by_no(order_no)
        assert row and row["order_status"] == 4, f"拒单后订单应为已取消(4): {row}"
        assert reason in (row["remark"] or ""), f"拒单原因未落库: {row}"
    finally:
        cleanup_order(order_no)
