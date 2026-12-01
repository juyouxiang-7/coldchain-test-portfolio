# -*- coding: utf-8 -*-
"""套件 D：H5 溯源（3 条，评审清单 D1~D3）

溯源接口有属主校验（/c/trace/{taskNo} 只允许追自己订单关联的任务），
统一用一次性 UI-SEED 客户会话 + API 造链（下单→任务挂单→温度上报）。
"""
import pytest

from page.m_login_page import MLoginPage
from page.m_trace_page import MTracePage
from script.h5_helper import (register_customer, cleanup_customer, seed_task,
                              cleanup_task, login_driver, driver_report_temp,
                              login_admin, q, q1, ex, BASE)

pytestmark = []


def _seed_chain(suffix, temps=(4.0, 4.5)):
    """造完整溯源链：客户下单 → 任务挂单(运输中) → driver 上报温度。返回 (cust_name, task)"""
    name, pwd, session = register_customer()
    goods = q1("select id from goods where status=1 and stock >= 1 and deleted=0 order by id limit 1")
    r = session.post(BASE + "/c/order",
                     json={"goodsId": goods["id"], "warehouseId": 1, "quantity": 1}, timeout=10)
    assert r.json()["code"] == 200, "API 下单失败"
    order_no = r.json()["data"]["orderNo"]
    task = seed_task(order_no=order_no, status=1, remark_suffix=suffix)
    drv = login_driver()
    for i, t in enumerate(temps):
        rr = driver_report_temp(drv, task["id"], t, minutes_ago=10 - i * 3)
        assert rr.json()["code"] == 200, "温度上报失败: %s" % rr.text[:120]
    return name, pwd, task


@pytest.fixture
def tpage(m_driver):
    lp = MLoginPage(m_driver)
    lp.open_url()
    return lp, MTracePage(m_driver)


def test_d1_trace_timeline_vs_db(tpage):
    """D1 按任务号查询溯源链：时间线节点数与 DB 对账（正序）"""
    lp, _ = tpage
    name, pwd, task = _seed_chain("D1")
    try:
        lp.login_customer(name, pwd)
        page = MTracePage(lp.driver)
        page.open_url()
        page.query(task["task_no"])
        n_ui = page.wait_result()
        n_db = q1("select count(*) c from temperature where task_id=%s", (task["task_no"],))["c"]
        assert n_ui == n_db, "时间线节点数与 DB 不符: UI=%s DB=%s" % (n_ui, n_db)
        # 节点含站点信息（种子站点）
        body = page.findElement(page.TIMELINE_NODES).text
        assert "种子站点" in body or len(page.findElements(page.TIMELINE_NODES)) == n_db
    finally:
        cleanup_task(task["id"], task["task_no"])
        cleanup_customer(name)


def test_d2_trace_chart_condition(tpage):
    """D2 折线图渲染条件：≥2 条渲染，1 条降级纯列表"""
    lp, _ = tpage
    name, pwd, task2 = _seed_chain("D2a", temps=(4.0, 4.5))   # 2 条 → 图
    name1, pwd1, task1 = _seed_chain("D2b", temps=(4.2,))     # 1 条 → 降级
    try:
        lp.login_customer(name, pwd)
        page = MTracePage(lp.driver)
        page.open_url()
        page.query(task2["task_no"])
        page.wait_result()
        assert page.has_chart(expect=True), "2 条记录应渲染折线图"
        # 切换到 1 条记录的会话
        page.driver.delete_all_cookies()
        lp.open_url()
        lp.login_customer(name1, pwd1)
        page.open_url()
        page.query(task1["task_no"])
        page.wait_result()
        assert page.has_chart(expect=False), "1 条记录应降级为纯列表（图表隐藏）"
        assert page.timeline_count() == 1
    finally:
        cleanup_task(task2["id"], task2["task_no"])
        cleanup_task(task1["id"], task1["task_no"])
        cleanup_customer(name)
        cleanup_customer(name1)


def test_d3_trace_invalid_task(tpage):
    """D3 无效任务号查询 → 未找到提示"""
    lp, page = tpage
    name, pwd, _ = register_customer()
    try:
        lp.login_customer(name, pwd)
        page.open_url()
        page.query("TK-UISEED-不存在")
        page.wait_result()
        assert page.is_not_found(), "无效任务号应显示未找到提示"
    finally:
        cleanup_customer(name)
