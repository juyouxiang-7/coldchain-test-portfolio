import uuid

from playwright.sync_api import expect

from pages.backend import GoodsPage, RecyclePage

from utils import queries as Q
from utils.seed import cleanup_goods_by_no
from utils import seed as S

def test_goods_create_edit_delete(admin_page):
    goods_no = f"PW-G-{uuid.uuid4().hex[:8].upper()}"
    name = f"PW冒烟货物-{uuid.uuid4().hex[:6]}"
    try:
        goods = GoodsPage(admin_page).open()
        goods.create(name, goods_no, price=12.5, stock=30)
        goods.search(goods_no)
        expect(goods.row(name)).to_be_visible()
        row = Q.goods_price_stock_deleted_by_no(goods_no)
        assert row and row["deleted"] == 0, f"新增货物未落库: {row}"
        assert float(row["price"]) == 12.5 and int(row["stock"]) == 30, f"初值不符: {row}"

        goods.edit_price(name, 19.9)
        row = Q.goods_price_deleted_by_no(goods_no)
        assert float(row["price"]) == 19.9, f"改价未落库: {row}"
        expect(goods.row(name)).to_contain_text("19.9")

        goods.delete(name)
        row = Q.goods_deleted_by_no(goods_no)
        assert row and row["deleted"] == 1, f"删除应为软删 deleted=1: {row}"
    finally:
        cleanup_goods_by_no(goods_no)

def test_goods_recycle_restore(admin_page):
    goods_no = f"PW-GR-{uuid.uuid4().hex[:8].upper()}"
    name = f"PW回收站货物-{uuid.uuid4().hex[:6]}"
    sup = Q.first_active_supplier_id()
    assert sup, "缺少供应商种子数据"
    try:
        S.insert_probe_goods_deleted(goods_no, name, sup['id'])

        rp = RecyclePage(admin_page).open()
        rp.switch_tab("商品", "goods")
        expect(rp.row(name)).to_be_visible()
        rp.restore(name)

        row = Q.goods_deleted_by_no(goods_no)
        assert row and row["deleted"] == 0, f"恢复后应 deleted=0: {row}"

        goods = GoodsPage(admin_page).open()
        goods.search(goods_no)
        expect(goods.row(name)).to_be_visible()
    finally:
        cleanup_goods_by_no(goods_no)
