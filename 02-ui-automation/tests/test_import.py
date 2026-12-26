import uuid

import pytest

from pages.backend import ImportPage

from utils import queries as Q
from utils.seed import cleanup_goods_by_no

def test_import_template_download_and_goods_success(admin_page, tmp_path):
    goods_no = f"PWIMP{uuid.uuid4().hex[:6].upper()}"
    rows = [{
        "goodsNo": goods_no, "goodsName": "PW导入货物", "goodsCategory": "水果",
        "supplierId": 1, "standardTemp": 4, "standardHumidity": 85, "shelfLife": 7,
        "unit": "箱", "price": 12.5, "stock": 20, "status": 1,
    }]
    try:
        imp = ImportPage(admin_page).open()
        filename = imp.download_template()
        assert filename == "goods_导入模板.xlsx", f"模板文件名不符: {filename}"

        path = imp.write_xlsx(rows, tmp_path / "goods.xlsx")
        imp.upload(path)
        body = imp.submit()
        assert body.get("code") == 200 and "共入库 1 条" in (body.get("msg") or ""), \
            f"导入失败: {body}"
        imp.expect_success("导入成功，共入库 1 条")

        row = Q.goods_full_by_no(goods_no)
        assert row and row["goods_name"] == "PW导入货物" and row["stock"] == 20, \
            f"导入商品未落库: {row}"
        assert row["supplier_id"] == 1 and float(row["price"]) == 12.5 and row["status"] == 1, \
            f"导入商品字段落库不符: {row}"
    finally:
        cleanup_goods_by_no(goods_no)

def test_import_file_selection_shows_preview_not_fake_success(admin_page, tmp_path):
    imp = ImportPage(admin_page).open()
    path = imp.write_xlsx([{
        "goodsNo": "PWPROBE01", "goodsName": "PW预览探针", "goodsCategory": "水果",
        "supplierId": 1, "standardTemp": 4, "stock": 1, "status": 1,
    }], tmp_path / "preview.xlsx")
    imp.upload_expect_preview(path)
    assert "✅" not in imp.body_text(), "仅选择文件（未提交）就出现了成功横幅"

def test_import_invalid_batch_rolls_back_all(admin_page, tmp_path):
    goods_no = f"PWIMPB{uuid.uuid4().hex[:6].upper()}"
    dup = Q.first_active_goods_no()
    assert dup, "缺少商品种子数据"
    valid_row = {
        "goodsNo": goods_no, "goodsName": "PW导入回滚货物", "goodsCategory": "水果",
        "supplierId": 1, "standardTemp": 4, "stock": 10, "status": 1,
    }
    dup_row = {
        "goodsNo": dup["goods_no"], "goodsName": "PW重复货物", "goodsCategory": "水果",
        "supplierId": 1, "standardTemp": 4, "stock": 10, "status": 1,
    }
    try:
        imp = ImportPage(admin_page).open()
        path = imp.write_xlsx([valid_row, dup_row], tmp_path / "bad.xlsx")
        imp.upload(path)
        body = imp.submit()
        assert body.get("code") != 200 and "校验失败" in (body.get("msg") or ""), \
            f"含错误行的批次应整批拒绝: {body}"
        errors = (body.get("data") or {}).get("errors") or []
        assert len(errors) == 1 and errors[0].get("row") == 2, f"错误行定位不符: {errors}"
        assert "已存在" in (errors[0].get("reason") or ""), f"错误原因不符: {errors}"

        imp.expect_error("校验失败", "第 2 行", "已存在")
        assert Q.goods_id_by_no(goods_no) is None, \
            "校验失败时第 1 行不应入库（整批回滚失效）"
    finally:
        cleanup_goods_by_no(goods_no)
