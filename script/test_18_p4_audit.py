# -*- coding: utf-8 -*-
"""P4 · L 组：审计检索（audit.html，F-06 审计可信度面）

L1 操作人精确过滤与 DB 勾稽（P1）
L3 检索空结果空态（P2）
⚠️ L2（按时间范围检索、边界含头含尾）未落用例：audit.html 无时间范围控件，
   后端 /audit/list 仅 operator + endpoint 两参数 —— 不可达路径，按裁决惯例
   转 RQ-06 需求确认项（审计检索是否需要时间范围由产品裁决）。

数据现状（2026-11-22）：sys_audit_log operator 分布 admin 8409 / dispatcher1 16 /
dispatcher2 8；审计页 @RequirePermission system:manage，仅 admin 可访问。
"""
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from page.backend_login_page import BackendLoginPage
from page.bk_audit_page import BkAuditPage
from script.h5_helper import q1


@pytest.fixture
def bk_admin(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login("admin", "123456")
    return m_driver


def _wait_rows_stable(driver, timeout=25):
    """等 tbody 行数连续 2 次采样一致（8409 行 DOM 拼装需要时间）"""
    last = -1
    for _ in range(int(timeout / 0.5)):
        n = len(driver.find_elements(By.XPATH, "//tbody[@id='auditBody']/tr[td]"))
        if n == last and n > 0:
            return n
        last = n
        time.sleep(0.5)
    return last


def test_l1_operator_filter_matches_db(bk_admin):
    """L1 按操作人过滤：页面行数 == DB 该操作人总数；抽样行操作人全等"""
    page = BkAuditPage(bk_admin)
    page.open_url()

    # ① dispatcher1（16 条，区分度最好：若过滤失效会混入 admin 8400+ 行）
    page.search(operator="dispatcher1")
    n_ui = _wait_rows_stable(bk_admin)
    n_db = q1("select count(*) c from sys_audit_log where operator='dispatcher1'")["c"]
    assert n_ui == n_db, "操作人过滤行数不符: UI=%d DB=%d" % (n_ui, n_db)
    ops = {r["operator"] for r in page.row_records()}
    assert ops == {"dispatcher1"}, "页面混入其他操作人: %s" % ops

    # ② admin（大数据量）：行数与 DB 对齐 + 前 20 行操作人全为 admin
    page.search(operator="admin")
    n_ui2 = _wait_rows_stable(bk_admin)
    n_db2 = q1("select count(*) c from sys_audit_log where operator='admin'")["c"]
    # 两次查询之间可能新增审计（页面加载本身是 GET 不记账），允许 5 条容差
    assert abs(n_ui2 - n_db2) <= 5, "admin 行数偏差过大: UI=%d DB=%d" % (n_ui2, n_db2)
    sample = page.row_records()[:20]
    assert sample and all(r["operator"] == "admin" for r in sample), \
        "admin 检索混入其他操作人: %s" % {r["operator"] for r in sample}


def test_l3_audit_empty_state(bk_admin):
    """L3 检索无结果 → 友好空态（不白屏、不报错）"""
    page = BkAuditPage(bk_admin)
    page.open_url()
    page.search(operator="UISEED-NOBODY-XYZ")
    assert page.is_empty_state(), "无结果时应显示「暂无审计记录」空态"
    # 页面骨架仍在（未白屏）
    body = bk_admin.find_element(By.TAG_NAME, "body").text
    assert "操作审计" in body or "审计" in body, "空态下页面骨架缺失"
