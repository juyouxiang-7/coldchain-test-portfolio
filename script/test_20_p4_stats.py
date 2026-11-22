# -*- coding: utf-8 -*-
"""P4 · N 组：温度统计页数值与 DB 对账（temperature.html）

N1 统计卡（正常/异常记录）与 DB 该任务 status 分布精确对账（P1，数错账最贵）
⚠️ N2（统计页时间范围切换口径一致）未落用例：temperature.html 统计卡无时间范围
   控件（口径为「页面显示任务范围内的全部温度记录」，无时间维度）——不可达，
   与 L2 合并转 RQ-04（报表/统计是否需要时间维度由产品裁决）。

口径（源码 temperature.html renderAllMatrices）：
  statNormal = displayTasks 范围内 status=1 记录数
  statAbnormal = displayTasks 范围内 status=0 记录数
按任务号筛选（filterTaskNo）后即为该任务分布 → 与 DB 精确对账。
注意：任务出发会自动登记首条温度（TaskFlowService.onDepart），故断言用
「DB 现算分布」而非假设条数。
"""
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from page.backend_login_page import BackendLoginPage
from page.bk_temperature_page import BackendTemperature
from script.h5_helper import (seed_task, cleanup_task, driver_report_temp,
                              login_driver, q, q1)


@pytest.fixture
def bk_admin(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login("admin", "123456")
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
