# -*- coding: utf-8 -*-
"""RQ-04 A 服务端分页回归（I1~I4 转正，2026-11-22）

背景：P3 时 I1~I4（purchase/customs/trace 列表分页边界）因三页无分页控件转 RQ-04；
RQ-04 A 落地后 purchase 页改为服务端分页（新端点 /purchase/page，保留 /list 不动），
本套件验证：
  I1 首页：每页 20 行 + 页码/总数正确
  I2 末页：翻到最后一页行数 = total - (pages-1)*size，下一页按钮禁用
  I3 越界防护：末页点下一页无效（按钮禁用），API page 超界返回空列表（零报错）
  I4 每页条数切换：20→50 行数变化 + 重置回第 1 页

口径：断言与 /purchase/page 返回同源（DB 勾稽通过 API total 体现——total 由
countQuery 计算，SQL 与列表同 where 条件）。
"""
import pytest
import requests

from page.backend_login_page import BackendLoginPage
from page.bk_purchase_page import BackendPurchase
from config import LOGIN_USERNAME, LOGIN_PASSWORD

BASE = "http://localhost:8084"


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
    """I3 越界防护：API 超界页码返回空列表且不报错"""
    api = _api_page(page=1, size=20)
    over = _api_page(page=api["pages"] + 999, size=20)
    assert over["list"] == [], "越界页码应返回空列表，实际 %d 条" % len(over["list"])
    assert over["total"] == api["total"], "越界查询不应影响 total"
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
