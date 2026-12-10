# -*- coding: utf-8 -*-
"""P4 · L 组：审计检索（audit.html，F-06 审计可信度面）

L1 操作人精确过滤与 DB 勾稽（P1）
L2 按时间范围检索、边界含头含尾（P1）—— RQ-06① 已落地：
   后端 /audit/list 加 startTime/endTime（endTime 侧 +1 天做半开区间，含头含尾），
   前端加日期控件 + 默认近 7 天（同时避免全表渲染的性能问题）
L3 检索空结果空态（P2）
RQ-06 剩余部分：温度统计卡时间口径（N2 来源）仍需产品先定口径，未落地。

权限：审计页 @RequirePermission system:manage，仅 admin 可访问。
"""
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from page.backend_login_page import BackendLoginPage
from page.bk_audit_page import BkAuditPage
from script.h5_helper import q1
from config import LOGIN_USERNAME, LOGIN_PASSWORD


@pytest.fixture
def bk_admin(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return m_driver


def _wait_rows_stable(driver, timeout=40):
    """等 tbody 数据行数连续 2 次采样一致（JS 计数，避免 XPath 全量遍历的开销）。

    注意：空结果时前端渲染的是一行 `colspan="7"` 的占位（「暂无审计记录」），
    它不是数据行，必须排除 —— 否则 0 条会被数成 1 行，与 DB 对账时表现为
    「UI=1 DB=0」的假失败。2026-12-10 修：dispatcher1 最近一条审计在 11-30，
    落到默认近 7 天窗口外，DB=0 而 UI 数到占位行，用例误报。
    """
    last = -1
    for _ in range(int(timeout / 0.4)):
        n = driver.execute_script(
            "return document.querySelectorAll('#auditBody tr').length")
        n_placeholder = driver.execute_script(
            "return document.querySelectorAll('#auditBody tr td[colspan]').length")
        n = max(n - n_placeholder, 0)
        if n == last:
            return n
        last = n
        time.sleep(0.4)
    return max(last, 0)


# 页面默认时间窗口 = 近 7 天（含今天），与前端 applyDefaultRange 同口径
DEFAULT_WINDOW_SQL = "create_time >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)"


def test_l1_operator_filter_matches_db(bk_admin):
    """L1 按操作人过滤：同时间窗口内页面行数与 DB 该操作人数对账；抽样行操作人全等。
    口径说明：RQ-06① 落地后页面默认近 7 天，DB 对账必须同窗口；RQ-07 后审计页改
    真分页（20 条/页），行数对账口径 = 首页行数 == min(20, DB total)，
    总数对账读分页条「共 N 条」与 DB 比对（翻页累加不稳定，以服务端 total 为准）"""
    page = BkAuditPage(bk_admin)
    page.open_url()

    # ① dispatcher1：区分度最好（若过滤失效会混入 admin 数据）
    page.search(operator="dispatcher1")
    n_ui = _wait_rows_stable(bk_admin)
    n_db = q1("select count(*) c from sys_audit_log where operator='dispatcher1' and "
              + DEFAULT_WINDOW_SQL)["c"]
    # 真分页口径：首页渲染 min(20, total) 行
    assert n_ui == min(20, n_db), \
        "操作人过滤首页行数不符（近7天窗口）: UI=%d DB=%d" % (n_ui, n_db)
    ops = {r["operator"] for r in page.row_records(limit=100)}
    assert ops <= {"dispatcher1"}, "页面混入其他操作人: %s" % ops

    # ② admin（窗口内仍有大量数据）：首页行数 = 每页上限 + 分页条总数与 DB 对齐（容差 5）
    page.search(operator="admin")
    n_ui2 = _wait_rows_stable(bk_admin)
    n_db2 = q1("select count(*) c from sys_audit_log where operator='admin' and "
               + DEFAULT_WINDOW_SQL)["c"]
    assert n_ui2 == 20, "admin 首页应渲染满 20 条（真分页）: UI=%d" % n_ui2
    # 分页条 total 与 DB 对账（两次查询之间可能新增审计，允许 5 条容差）
    total_txt = bk_admin.execute_script(
        "return (document.getElementById('auditPageInfo')||{}).textContent || ''")
    import re as _re
    m = _re.search(r'共 (\d+) 条', total_txt or '')
    assert m, "分页条未渲染总数: %r" % total_txt
    assert abs(int(m.group(1)) - n_db2) <= 5, \
        "分页条总数与 DB 不符: pagebar=%s DB=%d" % (m.group(1), n_db2)
    sample = page.row_records(limit=20)
    assert sample and all(r["operator"] == "admin" for r in sample), \
        "admin 检索混入其他操作人: %s" % {r["operator"] for r in sample}


@pytest.fixture
def audit_time_seeds():
    """插 5 条边界审计（operator=uiseedl2，围绕昨日构造），finally 清理：
    前日 23:59:59（外）· 当日 00:00:00（头）· 12:00:00（中）· 23:59:59（尾）· 后日 00:00:00（外）"""
    from datetime import date, timedelta
    from script.h5_helper import ex
    op = "uiseedl2"
    d = (date.today() - timedelta(days=1)).isoformat()      # 昨天
    prev = (date.today() - timedelta(days=2)).isoformat()
    nxt = date.today().isoformat()
    ex("delete from sys_audit_log where operator=%s", (op,))
    seeds = [(prev + " 23:59:59", "前日边界外"),
             (d + " 00:00:00", "当日头部"),
             (d + " 12:00:00", "当日中间"),
             (d + " 23:59:59", "当日尾部"),
             (nxt + " 00:00:00", "后日边界外")]
    for ts, tag in seeds:
        ex("""insert into sys_audit_log(operator, endpoint, http_method, params_digest,
              result_code, create_time) values (%s, %s, 'POST', 'seed', 200, %s)""",
           (op, "/uiseed/" + tag, ts))
    yield op, d
    ex("delete from sys_audit_log where operator=%s", (op,))


def test_l2_time_range_inclusive_boundaries(bk_admin, audit_time_seeds):
    """L2 时间范围检索含头含尾：start=end=昨日 → 命中 00:00:00/12:00:00/23:59:59，
    不含前日 23:59:59 与后日 00:00:00（RQ-06① 回归面）"""
    op, d = audit_time_seeds
    page = BkAuditPage(bk_admin)
    page.open_url()
    # 填入边界日期（start=end=昨日）后查询
    page.set_time_range(d, d)
    page.search(operator=op)

    recs = page.row_records()
    assert len(recs) == 3, "单日查询应命中 3 条（含头含尾），实际 %d 条: %s" % (
        len(recs), [r["endpoint"] for r in recs])
    tags = {r["endpoint"].split("/")[-1] for r in recs}
    assert tags == {"当日头部", "当日中间", "当日尾部"}, "命中集合不符: %s" % tags


def test_l3_audit_empty_state(bk_admin):
    """L3 检索无结果 → 友好空态（不白屏、不报错）"""
    page = BkAuditPage(bk_admin)
    page.open_url()
    page.search(operator="UISEED-NOBODY-XYZ")
    assert page.is_empty_state(), "无结果时应显示「暂无审计记录」空态"
    # 页面骨架仍在（未白屏）
    body = bk_admin.find_element(By.TAG_NAME, "body").text
    assert "操作审计" in body or "审计" in body, "空态下页面骨架缺失"
