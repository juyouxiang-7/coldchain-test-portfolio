# -*- coding: utf-8 -*-
"""RQ-04 A 服务端分页回归（I1~I4 转正，2026-11-22）

背景：P3 时 I1~I4（purchase/customs/trace 列表分页边界）因三页无分页控件转 RQ-04；
RQ-04 A 落地后 purchase 页改为服务端分页（新端点 /purchase/page，保留 /list 不动），
本套件验证：
  I1 首页：每页 20 行 + 页码/总数正确
  I2 末页：翻到最后一页行数 = total - (pages-1)*size，下一页按钮禁用
  I3 越界防护：末页点下一页无效（按钮禁用），API 越过末页返回空列表（零报错），
     且方案A分页深度上限（前 10000 条，size=20 即 500 页）之外返回 400 + 明确文案
  I4 每页条数切换：20→50 行数变化 + 重置回第 1 页

口径：断言与 /purchase/page 返回同源（DB 勾稽通过 API total 体现——total 由
countQuery 计算，SQL 与列表同 where 条件）。
"""
import os

import pymysql
import pytest
import requests

from page.backend_login_page import BackendLoginPage
from page.bk_purchase_page import BackendPurchase
from config import BASE, LOGIN_USERNAME, LOGIN_PASSWORD

DB_CFG = dict(host=os.getenv("DB_HOST", "localhost"),
              port=int(os.getenv("DB_PORT", "3306")),
              user=os.getenv("DB_USER", "root"),
              password=os.getenv("DB_PASSWORD", ""),
              database=os.getenv("DB_NAME", "transport_db"),
              charset="utf8mb4", autocommit=True)

SEED_PREFIX = "RQSEED-PG-"
NEED_ROWS = 21  # 每页 20 条，21 条才有第 2 页


@pytest.fixture(scope="module", autouse=True)
def ensure_paging_data():
    """分页用例要求列表超过 1 页（20 条/页）。

    云端是一次性库，种子只有 8 条采购单 → 只有 1 页：
      · i1 的前置断言 `total >= 21` 直接失败（实测 assert 9 >= 21）
      · i4 的 click_next 点不到下一页（末页按钮禁用）→ 10 秒超时
    本地库有 78 条历史数据，所以一直没暴露。这里不足时按前缀补足，模块结束清理。
    """
    conn = pymysql.connect(**DB_CFG)
    try:
        with conn.cursor() as cur:
            # 先清上一轮可能的残留（唯一键 order_no 会撞）
            cur.execute("delete from purchase_order_item where order_no like %s", (SEED_PREFIX + "%",))
            cur.execute("delete from purchase_order where order_no like %s", (SEED_PREFIX + "%",))
            cur.execute("select count(*) from purchase_order")
            have = cur.fetchone()[0]
            add = max(0, NEED_ROWS - have)
            if add:
                cur.execute("select (select id from supplier order by id limit 1),"
                            " (select id from warehouse order by id limit 1)")
                sid, wid = cur.fetchone()
                if sid and wid:
                    for i in range(add):
                        cur.execute(
                            "insert into purchase_order (order_no, supplier_id, warehouse_id,"
                            " total_amount, currency, order_status, order_time, remark,"
                            " create_time, update_time)"
                            " values (%s,%s,%s,0,'CNY',0,now(),%s,now(),now())",
                            ("%s%03d" % (SEED_PREFIX, i + 1), sid, wid, "分页用例前置数据"))
        yield
        with conn.cursor() as cur:
            cur.execute("delete from purchase_order_item where order_no like %s", (SEED_PREFIX + "%",))
            cur.execute("delete from purchase_order where order_no like %s", (SEED_PREFIX + "%",))
    finally:
        conn.close()


@pytest.fixture
def bk_admin(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return m_driver


def _api_page(**kw):
    s = requests.Session()
    s.post(BASE + "/api/login", json={"username": "admin", "password": LOGIN_PASSWORD})
    return s.get(BASE + "/purchase/page", params=kw).json()["data"]


def test_i1_first_page(bk_admin):
    """I1 首页：20 行；分页条显示 total/page/pages 与 API 一致"""
    api = _api_page(page=1, size=20)
    assert api["total"] >= 21, "前置：数据量应超过 1 页（当前 %d 条）" % api["total"]

    page = BackendPurchase(bk_admin)
    page.open_url()
    rows = page.get_order_row_count()
    assert rows == 20, "首页应为 20 行，实际 %d" % rows
    total, cur, pages = page.pagination_info()
    assert (total, cur, pages) == (api["total"], 1, api["pages"]), \
        "分页条与 API 不符: UI=(%d,%d,%d) API=(%d,1,%d)" % (total, cur, pages,
                                                          api["total"], api["pages"])
    assert page.is_prev_disabled(), "首页上一页应禁用"


def test_i2_last_page(bk_admin):
    """I2 末页：行数 = total-(pages-1)*size；下一页禁用"""
    api = _api_page(page=1, size=20)
    expect_last = api["total"] - (api["pages"] - 1) * 20

    page = BackendPurchase(bk_admin)
    page.open_url()
    for _ in range(api["pages"] - 1):
        page.click_next()
    rows = page.get_order_row_count()
    assert rows == expect_last, "末页行数应为 %d，实际 %d" % (expect_last, rows)
    _, cur, pages = page.pagination_info()
    assert cur == api["pages"], "当前页应为 %d，实际 %d" % (api["pages"], cur)
    assert page.is_next_disabled(), "末页下一页应禁用（越界防护）"


def test_i3_out_of_range_safe(bk_admin):
    """I3 越界防护：API 越过末页（深度上限内）返回空列表；超深度上限 400 明确拒绝"""
    api = _api_page(page=1, size=20)
    over = _api_page(page=api["pages"] + 1, size=20)
    assert over["list"] == [], "越界页码应返回空列表，实际 %d 条" % len(over["list"])
    assert over["total"] == api["total"], "越界查询不应影响 total"
    # 方案A：page*size>10000 拒绝（size=20 → 第 501 页起 400，不查库）
    s = requests.Session()
    s.post(BASE + "/api/login", json={"username": "admin", "password": LOGIN_PASSWORD})
    r = s.get(BASE + "/purchase/page", params={"page": 501, "size": 20}).json()
    assert r.get("code") == 400, "超限页应返回业务 400，实际 %s" % r.get("code")
    assert "最多可翻至第 500 页" in (r.get("msg") or ""), "超限文案不明确: %s" % r.get("msg")
    # UI 侧：末页后无法继续翻（按钮禁用），页面不出现异常
    page = BackendPurchase(bk_admin)
    page.open_url()
    for _ in range(api["pages"] - 1):
        page.click_next()
    assert page.is_next_disabled()
    body = bk_admin.find_element("tag name", "body").text
    assert "加载失败" not in body, "翻页不应出现加载失败提示"


def test_i4_page_size_switch(bk_admin):
    """I4 每页条数切换：20→50 行数与页数变化，且重置回第 1 页"""
    api20 = _api_page(page=1, size=20)
    api50 = _api_page(page=1, size=50)

    page = BackendPurchase(bk_admin)
    page.open_url()
    # 先翻到第 2 页，再切 50 条/页 → 应重置回第 1 页
    page.click_next()
    assert page.pagination_info()[1] == 2
    page.change_page_size(50)

    total, cur, pages = page.pagination_info()
    assert cur == 1, "切换每页条数后应重置到第 1 页，实际第 %d 页" % cur
    assert (total, pages) == (api50["total"], api50["pages"]), \
        "50 条/页页码不符: UI=(%d,%d) API=(%d,%d)" % (total, pages,
                                                      api50["total"], api50["pages"])
    expect_rows = min(50, api50["total"])
    rows = page.get_order_row_count()
    assert rows == expect_rows, "50 条/页首页应为 %d 行，实际 %d" % (expect_rows, rows)
