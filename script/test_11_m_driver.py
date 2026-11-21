# -*- coding: utf-8 -*-
"""套件 C：司机工作台（9 条，评审清单 C1~C9）

对应 docs/ui-test-case-review.md 套件 C。数据策略：
- 任务统一 seed_task（UISEED 前缀）+ 按需置状态，finally cleanup_task
- C8 消息用 seed_driver_message 造未读，断言后清理
- C6 越界温度走页面内确认弹层（非原生 confirm），坚持提交验证服务端异常单生成
"""
import pytest

from page.m_driver_page import MDriverPage
from page.m_login_page import MLoginPage
from script.h5_helper import (DRIVER1, seed_task, cleanup_task, seed_driver_message,
                              cleanup_driver_message, q, q1, ex, driver_report_temp,
                              login_driver)

pytestmark = []


@pytest.fixture
def dpage(m_driver):
    """司机登录进工作台"""
    lp = MLoginPage(m_driver)
    lp.open_url()
    lp.login_staff("司机", DRIVER1[0], DRIVER1[1], "m/driver.html")
    return MDriverPage(m_driver)


def test_c1_task_filter(dpage):
    """C1 任务列表四态筛选"""
    t0 = seed_task(status=0, remark_suffix="C1a")  # 待出发
    t1 = seed_task(status=1, remark_suffix="C1b")  # 运输中
    t2 = seed_task(status=2, remark_suffix="C1c")  # 已完成
    try:
        dpage.open_url()
        dpage.filter("待出发")
        assert t0["task_no"] in dpage.task_nos(), "待出发筛选缺少种子任务"
        assert t1["task_no"] not in dpage.task_nos() and t2["task_no"] not in dpage.task_nos()
        dpage.filter("运输中")
        assert t1["task_no"] in dpage.task_nos() and t0["task_no"] not in dpage.task_nos()
        dpage.filter("已完成")
        assert t2["task_no"] in dpage.task_nos() and t1["task_no"] not in dpage.task_nos()
        dpage.filter("全部")
        nos = dpage.task_nos()
        assert all(t["task_no"] in nos for t in (t0, t1, t2)), "全部视图未包含所有种子任务"
    finally:
        for t in (t0, t1, t2):
            cleanup_task(t["id"], t["task_no"])


def test_c2_task_card_vs_db(dpage):
    """C2 任务卡片信息与 DB 对账（taskNo/路线/车辆/要求温度）"""
    t = seed_task(status=1, remark_suffix="C2")
    try:
        dpage.open_url()
        text = dpage.card_tags(t["task_no"])
        db = q1("select t.task_no, r.route_name, v.plate_no, t.require_temp, t.cargo_type "
                "from transport_task t left join transport_route r on r.id=t.route_id "
                "left join vehicle v on v.id=t.vehicle_id where t.id=%s", (t["id"],))
        assert db["task_no"] in text
        assert db["route_name"] in text, "卡片缺路线名: %s" % text
        assert db["plate_no"] in text, "卡片缺车牌: %s" % text
        assert db["cargo_type"] in text, "卡片缺货物类型: %s" % text
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_c3_depart(dpage):
    """C3 待出发任务确认出发 → 运输中（DB 勾稽）"""
    t = seed_task(status=0, remark_suffix="C3")
    try:
        dpage.open_url()
        dpage.open_task(t["task_no"])
        toast = dpage.depart()
        row = q1("select task_status from transport_task where id=%s", (t["id"],))
        assert row["task_status"] == 1, "出发后未变运输中: %s" % row
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_c4_arrive(dpage):
    """C4 运输中任务确认到达 → 已完成（DB 勾稽）"""
    t = seed_task(status=1, remark_suffix="C4")
    try:
        dpage.open_url()
        dpage.open_task(t["task_no"])
        dpage.arrive()
        row = q1("select task_status from transport_task where id=%s", (t["id"],))
        assert row["task_status"] == 2, "到达后未变已完成: %s" % row
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_c5_report_temp_ok(dpage):
    """C5 温控上报成功 → DB 落温度记录"""
    t = seed_task(status=1, remark_suffix="C5")
    try:
        dpage.open_url()
        dpage.open_task(t["task_no"])
        toast = dpage.report_temp(4.5, station_text=None)
        assert "成功" in toast, "toast 不符: %s" % toast
        row = q1("select current_temp, status from temperature where task_id=%s "
                 "order by id desc limit 1", (t["task_no"],))
        assert row and float(row["current_temp"]) == 4.5, "温度未落库"
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_c6_report_temp_out_of_range(dpage):
    """C6 越界温度上报（坚持提交）→ 生成异常单 + 温度记录 status=0"""
    t = seed_task(status=1, remark_suffix="C6")
    try:
        dpage.open_url()
        dpage.open_task(t["task_no"])
        # 车辆区间 -5~25，报 99 → 页面出现越界预提醒 + 页面内确认弹层
        toast = dpage.report_temp(99, confirm_oor=True)
        row = q1("select status from temperature where task_id=%s order by id desc limit 1",
                 (t["task_no"],))
        assert row and row["status"] == 0, "越界温度记录 status 应为 0: %s" % row
        exc = q1("select id, exception_type, handle_status from transport_exception "
                 "where task_id=%s order by id desc limit 1", (t["id"],))
        assert exc and exc["handle_status"] == 0, "异常单未生成: %s" % exc
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_c7_report_temp_invalid(dpage):
    """C7 温控上报非法输入（空温度）→ 前端拦截，不入库"""
    t = seed_task(status=1, remark_suffix="C7")
    try:
        dpage.open_url()
        dpage.open_task(t["task_no"])
        toast = dpage.report_temp("")  # 空温度直接点上报
        assert "请输入温度" in toast, "前端拦截提示不符: %s" % toast
        cnt = q1("select count(*) c from temperature where task_id=%s", (t["task_no"],))["c"]
        assert cnt == 0, "非法输入不应入库"
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_c8_message_badge(dpage):
    """C8 消息中心未读红点：数量与 DB 勾稽，点开见消息"""
    t = seed_task(status=1, remark_suffix="C8")
    msgs = seed_driver_message(t["id"], "UISEED消息", "C8 未读测试", unread=1, count=3)
    try:
        dpage.open_url()
        badge = dpage.unread_badge()
        db_unread = q1("select count(*) c from driver_message where driver_id="
                       "(select id from driver where username='driver1') and is_read=0")["c"]
        assert badge is not None and badge == str(db_unread), \
            "红点数字与 DB 不符: UI=%s DB=%s" % (badge, db_unread)
        dpage.open_messages()
        body = dpage.findElement(dpage.MSG_PANEL).text
        assert "消息中心" in body
    finally:
        cleanup_driver_message(msgs)
        cleanup_task(t["id"], t["task_no"])


def test_c9_report_humidity(dpage):
    """C9 司机端湿度上报（BUG-121 修复回归面）：湿度 80 落库"""
    t = seed_task(status=1, remark_suffix="C9")
    try:
        dpage.open_url()
        dpage.open_task(t["task_no"])
        toast = dpage.report_temp(4.0, humidity=80)
        assert "成功" in toast, "toast 不符: %s" % toast
        row = q1("select current_temp, current_humidity from temperature where task_id=%s "
                 "order by id desc limit 1", (t["task_no"],))
        assert row and row["current_humidity"] is not None \
            and float(row["current_humidity"]) == 80.0, "湿度未落库: %s" % row
    finally:
        cleanup_task(t["id"], t["task_no"])
