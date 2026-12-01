# -*- coding: utf-8 -*-
"""P4 · M 组：异常告警 UI 面与处置闭环（exception.html / temperature.html）

M1 运输中越界 → 异常单在 exception 页可见（P0）
M2 UI 处置 → DB handle_status/handle_result/handler 勾稽 + 页面徽标更新（P0）
M3 处置后新越界再告警 + 未处置时重复越界去重（P0，与 API 去重口径互证）
M4 湿度异常独立展示（P1，批次⑥湿度启用——mini-stat temp/humidity 分离计数）

数据策略：任务 seed_task(status=1) + driver API 上报（UISEED 前缀），finally cleanup_task。
车辆区间 -5~25（报 30 判温度异常）；牛奶湿度标准 75-90（报 95 判湿度异常）。
"""
import pytest
from selenium.webdriver.common.by import By

from page.backend_login_page import BackendLoginPage
from page.bk_exception_page import BkExceptionPage
from page.bk_temperature_page import BackendTemperature
from script.h5_helper import (seed_task, cleanup_task, driver_report_temp,
                              login_driver, q1, q)
from config import LOGIN_USERNAME, LOGIN_PASSWORD

TEMP_OOR = 30      # 车辆 -5~25 → 越界
HUMID_OOR = 95     # 牛奶 75-90 → 越界


@pytest.fixture
def bk_admin(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return m_driver


def _mk_task(sfx):
    return seed_task(status=1, remark_suffix=sfx)


def _exceptions_of(task_id):
    return q("select id, exception_type, handle_status, handle_result, handler "
             "from transport_exception where task_id=%s order by id", (task_id,))


def _report_oor(t, minutes_ago=0):
    """越界温度上报（API 通道，规避 UI 确认弹层；异常单由服务端生成）。
    minutes_ago 递增规避 V17 幂等键 (task_id, plate, record_time) 同秒撞键"""
    drv = login_driver()
    r = driver_report_temp(drv, t["id"], TEMP_OOR, minutes_ago=minutes_ago)
    assert r.json()["code"] == 200, "越界温度上报失败: %s" % r.text[:150]


def test_m1_oor_visible_on_exception_page(bk_admin):
    """M1 运输中越界 → 异常单出现在 exception 页（任务/类型/状态三对齐 DB）"""
    t = _mk_task("M1")
    try:
        _report_oor(t)
        exc = [e for e in _exceptions_of(t["id"]) if e["exception_type"] == "温度异常"]
        assert exc, "越界后 DB 未生成温度异常单"
        eid = exc[-1]["id"]

        page = BkExceptionPage(bk_admin)
        page.open_url()
        row = page.find_row(eid)
        assert row, "异常单 #%d 未出现在 exception 页" % eid
        assert row["task"] == "#%d" % t["id"], "任务列不符: %s" % row["task"]
        assert row["type"] == "温度异常", "类型列不符: %s" % row["type"]
        assert row["status"] == "未处理", "状态列不符: %s" % row["status"]
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_m2_process_via_ui_updates_db(bk_admin):
    """M2 UI 处置「已处理」→ DB handle_status=2 + 结果落库 + handler 服务端注入"""
    t = _mk_task("M2")
    try:
        _report_oor(t)
        eid = [e for e in _exceptions_of(t["id"]) if e["exception_type"] == "温度异常"][-1]["id"]

        page = BkExceptionPage(bk_admin)
        page.open_url()
        page.open_process(eid)
        page.submit_process(2, "已联系司机降温，复测正常（UISEED 处置）")

        row = q1("select handle_status, handle_result, handler from transport_exception "
                 "where id=%s", (eid,))
        assert row["handle_status"] == 2, "DB 处置状态未更新: %s" % row
        assert row["handle_result"] and "降温" in row["handle_result"], \
            "处置结果未落库: %r" % row["handle_result"]
        assert row["handler"] == "admin", "处理人应由服务端注入 admin，实际: %r" % row["handler"]

        # 页面徽标同步
        page.refresh()
        assert page.find_row(eid)["status"] == "已处理", "页面状态徽标未更新"
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_m3_dedup_then_realert_after_process(bk_admin):
    """M3 去重口径互证：未处置时重复越界不新增；处置后再越界生成新单"""
    t = _mk_task("M3")
    try:
        _report_oor(t)
        first = [e for e in _exceptions_of(t["id"]) if e["exception_type"] == "温度异常"]
        assert len(first) == 1, "首条越界应生成 1 条异常: %d" % len(first)
        eid = first[0]["id"]

        # ① 未处置时重复越界 → 去重不新增（与 API 层 countOpenByType 口径互证；
        #    隔 1 分钟重报，规避 V17 幂等键）
        _report_oor(t, minutes_ago=1)
        assert len([e for e in _exceptions_of(t["id"])
                    if e["exception_type"] == "温度异常"]) == 1, "未处置重复越界不应新增异常"

        # ② UI 处置关闭
        page = BkExceptionPage(bk_admin)
        page.open_url()
        page.open_process(eid)
        page.submit_process(2, "已处置（UISEED M3）")

        # ③ 处置后再越界 → 新异常单（不同 id、未处理；再退 2 分钟规避幂等键）
        _report_oor(t, minutes_ago=2)
        after = [e for e in _exceptions_of(t["id"]) if e["exception_type"] == "温度异常"]
        assert len(after) == 2, "处置后再越界应新增异常单，实际 %d 条" % len(after)
        new_id = after[-1]["id"]
        assert new_id != eid and after[-1]["handle_status"] == 0, \
            "新异常单状态应为未处理: %s" % after[-1]

        page.refresh()
        assert page.find_row(new_id)["status"] == "未处理", "页面未显示新异常单"
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_m4_humidity_exception_displayed_separately(bk_admin):
    """M4 湿度异常独立展示：异常分析弹窗 temp/humidity 分类计数随种子增量正确
    （页面口径 getAbnormalType：temp=status 0；humidity=现算湿度标准越界，独立于 status；
     both=两者同时。故用「造数前后基线差值」断言，避免受全表存量影响）"""
    t1 = _mk_task("M4T")
    t2 = _mk_task("M4H")
    try:
        # ① 造数前基线
        page = BackendTemperature(bk_admin)
        page.open_url()
        page.click_abnormal_analysis()
        assert page.is_abnormal_modal_open(), "异常分析弹窗未打开"
        base_temp, base_hum, base_both = (page.get_mini_stat("temp"),
                                          page.get_mini_stat("humidity"),
                                          page.get_mini_stat("both"))

        # ② 造数：t1 只越温度（无湿度）；t2 温度正常 4℃ + 湿度 95（牛奶 75-90 越界）
        _report_oor(t1)
        drv = login_driver()
        r = driver_report_temp(drv, t2["id"], 4, humidity=HUMID_OOR)
        assert r.json()["code"] == 200, "湿度上报失败: %s" % r.text[:150]

        # ③ 刷新后重读
        page.open_url()
        page.click_abnormal_analysis()
        new_temp, new_hum, new_both = (page.get_mini_stat("temp"),
                                       page.get_mini_stat("humidity"),
                                       page.get_mini_stat("both"))

        assert new_temp - base_temp == 1, \
            "温度类异常应 +1（t1 温度越界）: %d -> %d" % (base_temp, new_temp)
        assert new_hum - base_hum == 1, \
            "湿度类异常应 +1（t2 仅湿度越界）: %d -> %d" % (base_hum, new_hum)
        assert new_both == base_both, \
            "both 类不应变化（种子未同时越界）: %d -> %d" % (base_both, new_both)
        # 独立性：湿度卡与温度卡分别渲染，湿度异常未被并入温度卡（批次⑥语义）
        assert new_temp >= 1 and new_hum >= 1, "两卡应分别展示两类异常"
    finally:
        cleanup_task(t1["id"], t1["task_no"])
        cleanup_task(t2["id"], t2["task_no"])
