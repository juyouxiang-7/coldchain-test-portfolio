# -*- coding: utf-8 -*-
"""P4 · N 组：温度统计页数值与 DB 对账（temperature.html）

N1 统计卡（正常/异常记录）与 DB 该任务 status 分布精确对账（P1，数错账最贵）
N2 统计时间范围口径一致（P2）—— RQ-06② 已落地

口径（源码 temperature.html renderAllMatrices）：
  statNormal = displayTasks 范围内 status=1 记录数
  statAbnormal = displayTasks 范围内 status=0 记录数
按任务号筛选（filterTaskNo）后即为该任务分布 → 与 DB 精确对账。
注意：任务出发会自动登记首条温度（TaskFlowService.onDepart），故断言用
「DB 现算分布」而非假设条数。
N2 统计时间范围口径（RQ-06② 已落地 2026-11-22）：下拉 全部/今日/近7天/近30天，
   口径 = 温度记录发生时间（recordTime）；默认「全部时间」与历史行为一致。
   用例验证：含 5 天前记录的任务在「今日」窗口下只计今天、切回「全部」恢复全量。
"""
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from page.backend_login_page import BackendLoginPage
from page.bk_temperature_page import BackendTemperature
from script.h5_helper import (seed_task, cleanup_task, driver_report_temp,
                              login_driver, q, q1)
from config import LOGIN_USERNAME, LOGIN_PASSWORD


@pytest.fixture
def bk_admin(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return m_driver


def test_n1_stat_cards_match_db(bk_admin):
    """N1 按任务筛选后：statNormal/statAbnormal == DB 该任务 status=1/0 记录数"""
    t = seed_task(status=1, remark_suffix="N1")
    try:
        drv = login_driver()
        # 2 条正常（4.0 / 5.0）+ 1 条越界（30）；时间错开规避 V17 幂等键
        for temp, ago in [(4.0, 3), (5.0, 2), (30, 1)]:
            r = driver_report_temp(drv, t["id"], temp, minutes_ago=ago)
            assert r.json()["code"] == 200, "温度上报失败: %s" % r.text[:150]

        # DB 现算分布（含出发自动登记的首条，基线口径）
        rows = q("select status, count(*) c from temperature where task_id=%s group by status",
                 (t["task_no"],))
        db = {r["status"]: r["c"] for r in rows}
        db_normal = db.get(1, 0)
        db_abnormal = db.get(0, 0)
        assert db_normal >= 2 and db_abnormal == 1, \
            "DB 分布异常（前置检查）: normal=%d abnormal=%d" % (db_normal, db_abnormal)

        page = BackendTemperature(bk_admin)
        page.open_url()
        page.input_filter_task_no(t["task_no"])
        # oninput 触发 renderAllMatrices；等统计卡反映该任务数值
        WebDriverWait(bk_admin, 15).until(
            lambda d: page.get_stat_abnormal() == db_abnormal
            and page.get_stat_normal() == db_normal)

        assert page.get_stat_normal() == db_normal, \
            "正常记录数与 DB 不符: UI=%d DB=%d" % (page.get_stat_normal(), db_normal)
        assert page.get_stat_abnormal() == db_abnormal, \
            "异常记录数与 DB 不符: UI=%d DB=%d" % (page.get_stat_abnormal(), db_abnormal)
    finally:
        cleanup_task(t["id"], t["task_no"])


def test_n2_stat_range_switching(bk_admin):
    """N2 时间范围切换口径一致（RQ-06②）：今日窗口只计今天记录，全部恢复全量；
    页面数值与 DB 同口径对账（record_time >= CURDATE()）"""
    t = seed_task(status=1, remark_suffix="N2")
    try:
        drv = login_driver()
        # 今天 1 条正常 + 5 天前 1 条正常（时间错开规避 V17 幂等键）
        r1 = driver_report_temp(drv, t["id"], 4.0, minutes_ago=1)
        assert r1.json()["code"] == 200, "上报失败: %s" % r1.text[:150]
        r2 = driver_report_temp(drv, t["id"], 5.0, minutes_ago=5 * 24 * 60)
        assert r2.json()["code"] == 200, "5 天前记录上报失败: %s" % r2.text[:150]

        db_all = q1("select count(*) c from temperature where task_id=%s and status=1",
                    (t["task_no"],))["c"]
        db_today = q1("select count(*) c from temperature where task_id=%s and status=1 "
                      "and record_time >= CURDATE()", (t["task_no"],))["c"]
        assert db_all > db_today, "前置：应同时存在今日与历史记录（all=%d today=%d）" % (
            db_all, db_today)

        page = BackendTemperature(bk_admin)
        page.open_url()
        page.input_filter_task_no(t["task_no"])
        page.set_stat_range("")          # 全部时间
        WebDriverWait(bk_admin, 15).until(lambda d: page.get_stat_normal() == db_all)

        page.set_stat_range("1")         # 今日
        WebDriverWait(bk_admin, 15).until(lambda d: page.get_stat_normal() == db_today)
        assert page.get_stat_normal() == db_today, \
            "今日窗口正常记录数不符: UI=%d DB今日=%d" % (page.get_stat_normal(), db_today)

        page.set_stat_range("")          # 切回全部 → 恢复全量（口径可逆）
        WebDriverWait(bk_admin, 15).until(lambda d: page.get_stat_normal() == db_all)
        assert page.get_stat_normal() == db_all, "切回全部后未恢复全量"
    finally:
        cleanup_task(t["id"], t["task_no"])
