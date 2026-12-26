import uuid

import pytest

from pages.h5 import (H5IndexPage, H5LoginPage, H5OrderDetailPage,
                      H5OrdersPage)

from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_order_chain,
                        insert_pw_order, register_customer, restore_goods_stock)
from utils import seed as S

def test_h5_submit_order_ok(h5_page):
    goods = Q.sale_goods_price()
    assert goods, "缺少有库存的在售商品"
    username, password = register_customer()
    try:
        H5LoginPage(h5_page).open().login_customer(username, password)
        H5IndexPage(h5_page).submit_order(goods["goods_name"], qty=5)
        order = Q.latest_customer_order_amount(username)
        assert order, "订单未落库"
        assert float(order["total_amount"]) == float(goods["price"]) * 5, \
            f"金额不符: {order} vs {goods}"
    finally:
        cnt = Q.count_orders_by_customer_username(username)["c"]
        if cnt:
            restore_goods_stock(goods["id"], 5)
        cleanup_customer(username)

def test_h5_order_list_filter_and_search(h5_page):
    goods = Q.sale_goods_name()
    assert goods, "缺少有库存的在售商品"
    username, password = register_customer()
    try:
        H5LoginPage(h5_page).open().login_customer(username, password)
        H5IndexPage(h5_page).submit_order(goods["goods_name"], qty=1)
        order = Q.latest_customer_order_no(username)
        assert order, "订单未落库"

        orders = H5OrdersPage(h5_page).open()
        orders.expect_card(order["order_no"], visible=True)
        orders.expect_status(order["order_no"], "待确认")

        orders.search(order["order_no"])
        orders.expect_card(order["order_no"], visible=True)
        # 搜索词保留 + 切「已签收」筛选：新单是待确认，应被过滤掉
        orders.filter_status("已签收")
        orders.expect_card(order["order_no"], visible=False)
        orders.filter_status("全部")
        orders.expect_card(order["order_no"], visible=True)
    finally:
        restore_goods_stock(goods["id"], 1)
        cleanup_customer(username)

def _cleanup_order_case(goods, username):
    """按库存差兜底回补（服务端未归还时由夹具补齐），再清客户与订单"""
    row = Q.latest_customer_order_status(username)
    if row:
        cur = Q.goods_stock_by_id(goods['id'])["stock"]
        if cur < goods["stock"]:
            restore_goods_stock(goods["id"], goods["stock"] - cur)
    cleanup_customer(username)

def _submit_qty2_for_cancel(h5_page):
    goods = Q.sale_goods_brief()
    assert goods, "缺少有库存的在售商品"
    username, password = register_customer()
    H5LoginPage(h5_page).open().login_customer(username, password)
    H5IndexPage(h5_page).submit_order(goods["goods_name"], qty=2)
    order = Q.latest_customer_order_brief(username)
    assert order and order["order_status"] == 0, f"新订单应为待确认: {order}"
    return goods, username, order

def test_h5_order_detail_cancel_sets_cancelled(h5_page):
    goods, username, order = _submit_qty2_for_cancel(h5_page)
    try:
        stock_after_submit = Q.goods_stock_by_id(goods['id'])["stock"]
        assert stock_after_submit == goods["stock"] - 2, \
            f"下单后库存应扣 2: {goods['stock']} -> {stock_after_submit}"

        H5OrderDetailPage(h5_page).open(order["id"]).cancel()
        Q.wait_order_cancelled(order['id'])
    finally:
        _cleanup_order_case(goods, username)

def test_h5_order_detail_cancel_restores_stock(h5_page):
    goods, username, order = _submit_qty2_for_cancel(h5_page)
    try:
        stock_after_submit = Q.goods_stock_by_id(goods['id'])["stock"]
        assert stock_after_submit == goods["stock"] - 2

        H5OrderDetailPage(h5_page).open(order["id"]).cancel()
        Q.wait_order_cancelled(order['id'])
        stock_after_cancel = Q.goods_stock_by_id(goods['id'])["stock"]
        assert stock_after_cancel == goods["stock"], \
            f"取消订单后库存应归还: {stock_after_submit} -> {stock_after_cancel}（基线 {goods['stock']}）"
    finally:
        _cleanup_order_case(goods, username)

def test_h5_confirm_receive_ui_feedback(h5_page):
    username, password = register_customer()
    suffix = uuid.uuid4().hex[:8].upper()
    order_no = f"PWR-{suffix}"
    task_no = f"PWT-{suffix}"
    try:
        cust = Q.customer_id_by_username(username)
        insert_pw_order(order_no, supplier_id=1, order_status=2, payment_status=1,
                        total_amount=10, remark="PW冒烟-收货", customer_id=cust["id"])
        S.insert_probe_task_smoke(task_no, order_no)

        H5LoginPage(h5_page).open().login_customer(username, password)
        orders = H5OrdersPage(h5_page).open()
        dialogs = []
        orders.receive(order_no, dialogs=dialogs)
        Q.wait_order_signed_by_no(order_no)
        # 先等卡片状态更新（Vue 渲染在 alert 之后），再断言弹窗文案，避免抢在 alert 前读取
        orders.expect_status(order_no, "已签收")
        assert dialogs and dialogs[-1] == "确认收货成功", f"前端结果提示与真实结果不符: {dialogs}"
    finally:
        cleanup_order_chain(order_no, restore_stock=False)
        cleanup_customer(username)
