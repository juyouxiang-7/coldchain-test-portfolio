import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession

from playwright.sync_api import expect

from pages.backend import RecyclePage, SupplierPage

from utils import queries as Q
from utils.seed import cleanup_goods_by_no, cleanup_supplier_by_name

def test_supplier_create_delete_and_restore(admin_page):
    name = f"PW冒烟供应商-{uuid.uuid4().hex[:6]}"
    goods_no = f"PW-GRST-{uuid.uuid4().hex[:6].upper()}"
    try:
        sp = SupplierPage(admin_page).open()
        sp.create(name)
        row = Q.supplier_deleted_by_name(name)
        assert row and row["deleted"] == 0, f"新增供应商未落库: {row}"
        expect(sp.row(name)).to_be_visible()

        sp.toast_gone()
        body = sp.delete(name)
        assert body.get("code") == 200, f"无引用供应商应可删除: {body}"
        expect(sp.row(name)).to_have_count(0)
        assert Q.supplier_deleted_by_name(name)["deleted"] == 1, "删除应为软删 deleted=1"

        rp = RecyclePage(admin_page).open().expect_scope_note()
        rp.switch_tab("供应商", "supplier")
        expect(rp.row(name)).to_be_visible()
        rp.restore(name)
        assert Q.supplier_deleted_by_name(name)["deleted"] == 0, "恢复后应 deleted=0"

        # verify_r9 A1：恢复后引用链可用（能重新挂商品）
        sup_id = Q.supplier_id_by_name(name)["id"]
        api = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
        r = api.post("/goods/add", {"goodsNo": goods_no, "goodsName": "PW恢复后挂货",
                                    "goodsCategory": "水果", "supplierId": sup_id,
                                    "standardTemp": 4, "unit": "箱", "price": 1, "status": 1})
        assert r.code == 200, f"恢复后的供应商应可被商品引用: {r}"
        assert Q.count_goods_by_no_supplier_id(goods_no, sup_id)["c"] == 1, "恢复后挂商品未落库"
    finally:
        cleanup_goods_by_no(goods_no)
        cleanup_supplier_by_name(name)

def test_supplier_delete_blocked_when_referenced(admin_page):
    sup = Q.first_supplier_row()
    assert sup, "缺少 supplier id=1 种子数据"
    n_ref = Q.count_order_by_supplier_id(sup['id'])["c"]
    assert n_ref > 0, "前置：supplier1 应被采购单引用"

    sp = SupplierPage(admin_page).open()
    body = sp.try_delete_blocked(sup["supplier_name"])
    assert str(n_ref) in (body.get("msg") or ""), f"拦截文案应带引用数 {n_ref}: {body}"
    assert Q.supplier_deleted_by_id(sup['id'])["deleted"] == 0, "被引用供应商不应被软删"
