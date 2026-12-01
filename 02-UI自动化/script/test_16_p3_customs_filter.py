# -*- coding: utf-8 -*-
"""P3 · I 组：报关状态机筛选四态枚举遍历（4 条，P0）

依据：BUG-120 修复后口径统一为后端 STATUS_TEXT——0待报关/1报关中/2放行/3报关受阻。
断言策略（DB 勾稽优先）：
  - 种子：四态各插 1 条 UISEED-P3 报关单（declaration_no 打标签），finally 清理
  - 每态筛选后：种子对应单可见 + 该行徽标文本 = 期望文案 + 页面可见行徽标
    全部等于所选状态文案（前后端任一层过滤，最终呈现必须无混态）
  - DB 对账：该状态总量 c_db 与页面行数一致性只做「页面非空 + 徽标无混态」软对账
    （列表无分页全量渲染，前后端双层过滤下精确行数对账以种子可见性为准）

⚠️ I1~I4（分页边界/每页条数切换）未落用例：purchase/customs/trace 三页
   均无分页控件（全量渲染 /xxx/list 无分页参数）——不可达路径，按用户裁决
   惯例转 RQ-04 需求确认项（分页是否要做由产品裁决），不写假用例。
"""
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from page.backend_login_page import BackendLoginPage
from page.bk_customs_page import BackendCustoms
from script.h5_helper import q, q1, ex
from config import LOGIN_USERNAME, LOGIN_PASSWORD

STATUS_TEXT = {0: "待报关", 1: "报关中", 2: "放行", 3: "报关受阻"}
REF_ORDER_NO = "PO-20260515-001"  # supplier1 名下真实订单，满足报关单→订单逻辑关联


@pytest.fixture
def bk_admin(m_driver):
    from page.backend_login_page import BackendLoginPage
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return m_driver


@pytest.fixture
def customs_seeded():
    """插入四态种子报关单（declaration_no 带 UISEED-P3 标签），finally 清理"""
    no = q1("select count(*) c from customs_declaration")["c"] + 1000
    seeds = []
    for status in range(4):
        decl_no = "UISEED-P3-%d" % (no + status)
        ex("""insert into customs_declaration
              (order_no, declaration_no, cargo_name, origin, weight, value, port,
               customs_status, declare_time, remark, create_time)
              values (%s, %s, %s, '中国', 100.5, 999.99, '深圳口岸', %s, now(),
                      'UISEED-P3 四态筛选种子', now())""",
           (REF_ORDER_NO, decl_no, "UISEED-P3货物-状态%d" % status, status))
        seeds.append((decl_no, status))
    yield seeds
    ex("delete from customs_declaration where declaration_no like 'UISEED-P3-%%'")


def _filter_and_read_rows(page, status_value):
    """选状态下拉 → 点查询 → 等行刷新 → 返回 [(declaration_no, 徽标文本)]"""
    page.click(page.RESET_BTN)  # 先重置，避免上一态过滤残留影响
    time.sleep(0.6)
    sel = page.findElement(page.STATUS_FILTER)
    sel.find_element(By.XPATH, "./option[@value='%s']" % status_value).click()
    page.click(page.QUERY_BTN)
    time.sleep(1.2)  # axios 拉列表 + Alpine 渲染
    rows = []
    for tr in page.findElements(page.CUSTOMS_ROWS):
        tds = tr.find_elements(By.TAG_NAME, "td")
        if len(tds) < 7:
            continue
        decl_no = tds[2].text.strip()
        badge = tds[5].text.strip()
        rows.append((decl_no, badge))
    return rows


@pytest.mark.parametrize("status_value,status_key", [("0", 0), ("1", 1), ("2", 2), ("3", 3)])
def test_i5_to_i8_customs_status_filter_enum(bk_admin, customs_seeded, status_value, status_key):
    """I5~I8 四态筛选枚举遍历：种子可见 + 徽标文本与状态机口径一致 + 无混态"""
    expect_text = STATUS_TEXT[status_key]
    seed_no, _ = [s for s in customs_seeded if s[1] == status_key][0]

    page = BackendCustoms(bk_admin)
    page.open_url()
    time.sleep(1.5)

    rows = _filter_and_read_rows(page, status_value)
    assert rows, "状态 %s 筛选后无任何行" % expect_text

    # ① 种子对应单可见
    assert seed_no in [r[0] for r in rows], \
        "种子报关单 %s 未出现在状态 %s 筛选结果中" % (seed_no, expect_text)

    # ② 无混态：页面所有行的徽标文本必须等于所选状态文案
    mixed = [(n, b) for n, b in rows if b != expect_text]
    assert not mixed, \
        "状态 %s 筛选出现混态行（BUG-120 回归面）: %s" % (expect_text, mixed[:5])

    # ③ DB 对账：该状态在库记录 ≥ 种子可见数（列表全量渲染无分页）
    c_db = q1("select count(*) c from customs_declaration where customs_status=%s",
              (status_key,))["c"]
    assert c_db >= 1, "DB 状态 %s 记录数异常" % status_key
