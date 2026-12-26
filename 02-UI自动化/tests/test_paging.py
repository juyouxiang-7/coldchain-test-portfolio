import pytest

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
from pages.backend import PurchasePage
from utils.seed import cleanup_paging_rows, seed_paging_rows


@pytest.fixture(scope="module", autouse=True)
def paging_data():
    seed_paging_rows()
    yield
    cleanup_paging_rows()


def _api_page(**kw):
    api = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    params = {"page": 1, "size": 20}
    params.update(kw)
    r = api.get("/purchase/page", params)
    assert r.code == 200, f"采购分页查询失败: {r}"
    return r.data


def test_i1_first_page(admin_page):
    api = _api_page(page=1, size=20)
    assert api["total"] >= 21, f"前置数据不足一页: total={api['total']}"
    p = PurchasePage(admin_page).open()
    assert p.row_count() == 20
    assert p.pagination_info() == (api["total"], 1, api["pages"])
    p.expect_prev_disabled()


def test_i2_last_page(admin_page):
    api = _api_page(page=1, size=20)
    expect_last = api["total"] - (api["pages"] - 1) * 20
    p = PurchasePage(admin_page).open()
    for _ in range(api["pages"] - 1):
        p.click_next()
    assert p.row_count() == expect_last
    assert p.pagination_info()[1] == api["pages"]
    p.expect_next_disabled()


def test_i4_page_size_switch(admin_page):
    api20 = _api_page(page=1, size=20)
    api50 = _api_page(page=1, size=50)
    p = PurchasePage(admin_page).open()
    p.click_next()
    assert p.pagination_info()[1] == 2
    total, cur, pages = p.change_page_size(50)
    assert cur == 1, f"切换每页条数应回到第 1 页，实际 {cur}"
    assert total == api20["total"]
    assert (total, pages) == (api50["total"], api50["pages"])
    assert p.row_count() == min(50, api50["total"])


def test_i3_out_of_range_safe(admin_page):
    """越界页码：越过末页返回空列表；超深度上限 400 明确拒绝；UI 末页无法继续翻且无错误提示"""
    api = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    first = api.get("/purchase/page", {"page": 1, "size": 20})
    assert first.code == 200 and first.data, f"采购分页查询失败: {first}"
    data = first.data

    over = api.get("/purchase/page", {"page": data["pages"] + 1, "size": 20})
    assert over.code == 200, f"越过末页应返回正常空列表: {over}"
    assert over.data["list"] == [], f"越界页码应返回空列表: {len(over.data['list'])} 条"
    assert over.data["total"] == data["total"], "越界查询不应改变 total"

    deep = api.get("/purchase/page", {"page": 501, "size": 20})
    assert deep.code == 400, f"超深度上限应业务 400: {deep}"
    assert "最多可翻至第 500 页" in deep.msg, f"超限文案不明确: {deep.msg}"

    p = PurchasePage(admin_page).open()
    for _ in range(data["pages"] - 1):
        p.click_next()
    p.expect_next_disabled()
    p.expect_no_load_error()
