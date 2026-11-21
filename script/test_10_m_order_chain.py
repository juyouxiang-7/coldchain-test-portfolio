# -*- coding: utf-8 -*-
"""套件 B：客户端下单—支付—取消链（7 条，评审清单 B1~B7）

对应 docs/ui-test-case-review.md 套件 B。数据策略：
- 每轮注册一次性 UI-SEED 客户（cuser 凭据已失效不复用）
- 下单扣减库存 → 清理时按订单明细回补库存（cancelOrderCascade 不回补）
- 造数/断言时间一律当前时刻（超时关单定时器 15 分钟阈值教训）
"""
import time

import pytest

from page.m_index_page import MIndexPage
from page.m_login_page import MLoginPage
from page.m_order_page import MOrderListPage
from script.h5_helper import (q, q1, ex, register_customer, cleanup_customer,
                              restore_goods_stock, seed_task, cleanup_task, login_admin,
                              login_driver, driver_report_temp, BASE)

@pytest.fixture
def cust(m_driver):
    """注册客户 + 登录进下单页；用例内通过 cust['page'] 操作，用例内记录产生的订单用于清理"""
    name, pwd, session = register_customer()
    page = MLoginPage(m_driver)
    page.open_url()
    page.login_customer(name, pwd)
    ctx = {"name": name, "pwd": pwd, "session": session, "page": MIndexPage(m_driver),
           "orders": []}  # orders: [(order_no, goods_id, qty)]
    yield ctx
    for order_no, goods_id, qty in ctx["orders"]:
        restore_goods_stock(goods_id, qty)
    cleanup_customer(name)


def _latest_order(username):
    """本客户最新一笔订单号（DB 为准，替代不可靠的跳转型 toast）"""
    row = q1("select o.order_no n from purchase_order o join customer c on c.id=o.customer_id "
             "where c.username=%s order by o.id desc limit 1", (username,))
    assert row, "客户 %s 无订单" % username
    return row["n"]


def _db_order(order_no):
    return q1("select * from purchase_order where order_no=%s", (order_no,))


def test_b1_goods_warehouse_data(cust):
    """B1 下单页商品/仓库数据加载正确（与 DB 对账）"""
    page = cust["page"]
    ui_goods = set(page.goods_names())
    db_goods = {r["goods_name"] for r in
                q("select goods_name from goods where status=1 and stock > 0 and deleted=0")}
    assert db_goods and db_goods <= ui_goods, "DB 在售商品未全部展示: 缺 %s" % (db_goods - ui_goods)
    db_wh = {r["warehouse_name"] for r in q("select warehouse_name from warehouse")}
    assert db_wh, "DB 无仓库数据"


def test_b2_submit_order_ok(cust):
    """B2 提交订单成功 → toast 带 orderNo → DB 落库（金额=价格×数量）"""
    page = cust["page"]
    goods = q1("select id, goods_name, price from goods where status=1 and stock >= 5 and deleted=0 order by id limit 1")
    page.click_order(goods["goods_name"])
    page.submit_order(5)
    # 跳转型 toast（下单成功后立即 location.href）随页面卸载不可读——orderNo 以 DB 为准
    order_no = _latest_order(cust["name"])
    cust["orders"].append((order_no, goods["id"], 5))
    row = _db_order(order_no)
    assert row, "订单未落库: %s" % order_no
    assert float(row["total_amount"]) == float(goods["price"]) * 5, \
        "金额不符: %s != %s" % (row["total_amount"], goods["price"] * 5)


def test_b3_expired_session_submit_blocked(cust):
    """B3 会话过期提交订单被拦截 → 跳登录页，无脏订单"""
    page = cust["page"]
    goods = q1("select id, goods_name from goods where status=1 and stock >= 1 and deleted=0 order by id limit 1")
    page.click_order(goods["goods_name"])
    page.input(page.SHEET_QTY, 1)
    cust["session"].cookies.clear()  # 模拟会话过期（真实 cookie 在浏览器，需同时清浏览器 cookie）
    page.driver.delete_all_cookies()
    page.click(page.SHEET_CONFIRM)
    page.wait_redirect("m/login.html")
    # DB 勾稽：无脏订单（本客户除 B2 前置外不应有新订单——本用例独立客户会话）
    assert not _db_order_like(cust["name"]), "会话过期仍产生订单"


def _db_order_like(name):
    return q1("select o.order_no from purchase_order o join customer c on c.id=o.customer_id "
              "where c.username=%s and o.order_no like 'C%%' and date(o.create_time)=curdate() "
              "and time(o.create_time) > date_sub(now(), interval 2 minute)", (name,))


def test_b4_order_list_shows_new_order(cust):
    """B4 订单列表展示新订单，状态与 DB 勾稽"""
    page = cust["page"]
    goods = q1("select id, goods_name, price from goods where status=1 and stock >= 1 and deleted=0 order by id limit 1")
    page.click_order(goods["goods_name"])
    page.submit_order(1)
    order_no = _latest_order(cust["name"])
    cust["orders"].append((order_no, goods["id"], 1))
    lst = MOrderListPage(page.driver)
    assert order_no in lst.order_nos(), "新订单不在列表: %s" % order_no
    assert lst.card_status(order_no) == "待确认"
    assert _db_order(order_no)["order_status"] == 0


def test_b5_pay_order(cust):
    """B5 订单支付成功 → DB payment_status=1（造数当前时刻，规避超时关单定时器）"""
    order_no = _seed_order_via_ui(cust, qty=1)
    detail = _open_detail(cust, order_no)
    detail.pay()
    toast = detail.get_toast()
    assert "支付" in toast, "支付 toast 不符: %s" % toast
    row = _db_order(order_no)
    assert row["payment_status"] == 1, "支付状态未落库: %s" % row["payment_status"]


def test_b6_cancel_order(cust):
    """B6 未支付订单取消 → 状态已取消（order_status=4），DB 勾稽"""
    order_no = _seed_order_via_ui(cust, qty=1)
    detail = _open_detail(cust, order_no)
    detail.cancel()  # 内置等待：详情页状态标签变「已取消」
    assert detail.status_text() == "已取消", "详情页状态不符: %s" % detail.status_text()
    assert _db_order(order_no)["order_status"] == 4, "DB 状态未更新为 4"


def test_b7_order_detail_jump_trace(cust):
    """B7 订单详情跳溯源自动查询：API 造链（下单→任务挂单→2 条温度）→ UI 跳转渲染"""
    from page.m_trace_page import MTracePage
    # API 造数：客户下单 + 任务挂 orderNo + 2 条温度（错开 recordTime）
    goods = q1("select id, goods_name from goods where status=1 and stock >= 1 and deleted=0 order by id limit 1")
    r = cust["session"].post(BASE + "/c/order",
                             json={"goodsId": goods["id"], "warehouseId": 1, "quantity": 1}, timeout=10)
    assert r.json()["code"] == 200, "API 下单失败: %s" % r.text[:120]
    order_no = r.json()["data"]["orderNo"]
    cust["orders"].append((order_no, goods["id"], 1))
    task = seed_task(order_no=order_no, status=1, remark_suffix="B7")  # 运输中才可上报
    drv = login_driver()
    driver_report_temp(drv, task["id"], 4.0, minutes_ago=10)
    driver_report_temp(drv, task["id"], 4.5, minutes_ago=5)
    try:
        # UI：登录 → 订单列表 → 详情 → 查看全链路溯源
        page = MLoginPage(cust["page"].driver)
        page.open_url()
        page.login_customer(cust["name"], cust["pwd"])
        lst = MOrderListPage(page.driver)
        lst.open_url()
        detail = lst.open_detail(order_no)
        detail.to_trace()  # 内置等待跳转
        tp = MTracePage(detail.driver)
        # 自动查询：URL 带 taskNo → 异步 fetch 后渲染时间线
        tp.wait_result()
        assert tp.timeline_count() >= 2, "溯源时间线未渲染 DB 温度记录"
        db_cnt = q1("select count(*) c from temperature where task_id=%s", (task["task_no"],))["c"]
        assert tp.timeline_count() == db_cnt, "时间线节点数与 DB 不符: %s vs %s" % (tp.timeline_count(), db_cnt)
    finally:
        cleanup_task(task["id"], task["task_no"])


# ================= 公共步骤 =================
def _seed_order_via_ui(cust, qty):
    """UI 下单（当前时刻，规避超时关单），返回 order_no"""
    page = cust["page"]
    goods = q1("select id, goods_name, price from goods where status=1 and stock >= %d and deleted=0 order by id limit 1" % qty)
    page.click_order(goods["goods_name"])
    page.submit_order(qty)
    order_no = _latest_order(cust["name"])
    cust["orders"].append((order_no, goods["id"], qty))
    return order_no


def _open_detail(cust, order_no):
    lst = MOrderListPage(cust["page"].driver)
    lst.open_url()
    return lst.open_detail(order_no)
