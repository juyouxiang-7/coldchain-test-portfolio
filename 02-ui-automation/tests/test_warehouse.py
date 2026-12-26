import uuid

import pytest

from pages.backend import WarehousePage

from utils import queries as Q
from utils.seed import cleanup_warehouse_by_name

def test_warehouse_create_search_edit_delete(admin_page):
    name = f"PW冒烟仓-{uuid.uuid4().hex[:6]}"
    new_name = name + "-改"
    try:
        wh = WarehousePage(admin_page).open()
        wh.create(name, address="云南省磨憨口岸PW路1号", wtype="口岸仓",
                  min_temp="2.0", max_temp="8.0", manager="PW仓管", phone="13900010001")
        row = Q.warehouse_by_name(name)
        assert row and row["warehouse_type"] == "口岸仓" and row["status"] == 1, \
            f"仓库未按表单落库: {row}"
        assert float(row["min_temp"]) == 2.0 and float(row["max_temp"]) == 8.0, \
            f"温控区间落库不符: {row}"
        assert row["manager_name"] == "PW仓管", f"管理员落库不符: {row}"

        wh.search(name)
        wh.expect_card_visible(name)
        wh.filter_status("停用")
        wh.expect_card_absent(name)
        wh.filter_status("全部状态")
        wh.expect_card_visible(name)

        wh.edit(name, new_name=new_name, new_address="云南省磨憨口岸PW路2号")
        row2 = Q.warehouse_brief_by_name(new_name)
        assert row2 and row2["address"] == "云南省磨憨口岸PW路2号", f"编辑未落库: {row2}"
        wh.search(new_name)
        wh.expect_card_visible(new_name)

        wh.delete(new_name)
        assert Q.warehouse_id_by_name(new_name) is None, \
            "删除后仓库仍存在"
    finally:
        cleanup_warehouse_by_name(name)
        cleanup_warehouse_by_name(new_name)

def test_warehouse_delete_referenced_blocked(admin_page):
    target = Q.warehouse1_name()
    assert target, "缺少仓库种子数据"
    name = target["warehouse_name"]
    wh = WarehousePage(admin_page).open()
    body = wh.delete(name, expect_ok=False)
    assert body.get("code") != 200 and "引用" in (body.get("msg") or ""), \
        f"被引用仓库删除应被拦截并说明引用: {body}"
    wh.expect_card_visible(name)
    assert Q.warehouse_id_by_name(name), "被引用仓库被误删"

def test_warehouse_duplicate_name_rejected(admin_page):
    name = f"PW重名仓-{uuid.uuid4().hex[:6]}"
    try:
        wh = WarehousePage(admin_page).open()
        wh.create(name)
        body = wh.try_create_expect_reject(name)
        assert body.get("code") != 200 and "已存在" in (body.get("msg") or ""), \
            f"重名仓库应被拒绝: {body}"
        assert Q.count_warehouse_by_name(name)["c"] == 1, "重复提交产生了第二条同名仓库"
        wh.close_modal_if_open()
    finally:
        cleanup_warehouse_by_name(name)

def test_warehouse_duplicate_keeps_modal_with_feedback(admin_page):
    name = f"PW重名提示仓-{uuid.uuid4().hex[:6]}"
    try:
        wh = WarehousePage(admin_page).open()
        wh.create(name)
        wh.try_create_expect_reject(name)
        assert wh.modal_open(), "重名拒绝后弹窗被关闭，页面没有任何失败提示"
    finally:
        cleanup_warehouse_by_name(name)
