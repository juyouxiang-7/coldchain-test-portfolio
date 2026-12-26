import uuid

import pytest

from pages.backend import VehiclePage

from utils import queries as Q
from utils.seed import cleanup_vehicle_by_plate, reset_driver_vehicle

def test_vehicle_create_search_edit_delete(admin_page):
    plate = f"PWV{uuid.uuid4().hex[:6].upper()}"
    new_type = "PW冷藏车改"
    try:
        vp = VehiclePage(admin_page).open()
        vp.add(plate, vtype="冷藏车", max_load="8.5", temp_min="-20", temp_max="5",
               status_label="闲置")
        row = Q.vehicle_by_plate(plate)
        assert row and row["vehicle_type"] == "冷藏车" and row["vehicle_status"] == 0, \
            f"车辆未落库: {row}"
        assert float(row["max_load"]) == 8.5 and float(row["temp_min"]) == -20, \
            f"载重/温控落库不符: {row}"
        assert float(row["temp_max"]) == 5 and row["driver_id"] is None, f"温控上限落库不符: {row}"

        vp.search(plate)
        vp.expect_row_visible(plate)
        vp.filter_status("运行中")
        vp.expect_row_absent(plate)
        vp.reset()
        vp.expect_row_visible(plate)

        vp.edit(plate, new_type=new_type, status_label="维修中")
        row2 = Q.vehicle_type_status_by_id(row['id'])
        assert row2["vehicle_type"] == new_type and row2["vehicle_status"] == 2, \
            f"编辑未落库: {row2}"
    finally:
        cleanup_vehicle_by_plate(plate)

def test_vehicle_delete_via_ui(admin_page):
    plate = f"PWVX{uuid.uuid4().hex[:6].upper()}"
    try:
        vp = VehiclePage(admin_page).open()
        vp.add(plate, vtype="冷藏车", max_load="6", temp_min="-18", temp_max="4",
               status_label="闲置")
        body = vp.delete(plate)
        assert body.get("code") == 200, f"删除车辆失败: {body}"
        assert Q.vehicle_id_by_plate_no(plate) is None, \
            "删除后车辆仍存在"
    finally:
        cleanup_vehicle_by_plate(plate)

def test_vehicle_duplicate_plate_rejected(admin_page):
    plate = f"PWD{uuid.uuid4().hex[:6].upper()}"
    try:
        vp = VehiclePage(admin_page).open()
        vp.add(plate, vtype="冷藏车", max_load="6", temp_min="-18", temp_max="4",
               status_label="闲置")
        body = vp.try_add_expect_reject(plate)
        assert body.get("code") != 200 and "已存在" in (body.get("msg") or ""), \
            f"重复车牌应被拒绝: {body}"
        vp.expect_toast("已存在")
        vp.close_modal()
        assert Q.count_vehicle_by_plate_no(plate)["c"] == 1, \
            "重复车牌产生了第二条车辆"
    finally:
        cleanup_vehicle_by_plate(plate)

def test_vehicle_bind_and_unbind_driver(admin_page):
    plate = f"PWB{uuid.uuid4().hex[:6].upper()}"
    driver = Q.any_free_active_driver()
    assert driver, "缺少未绑车的在职司机"
    try:
        vp = VehiclePage(admin_page).open()
        vp.add(plate, vtype="冷藏车", max_load="6", temp_min="-18", temp_max="4",
               status_label="闲置")
        vp.bind_driver(plate, driver["id"])
        v = Q.vehicle_driver_id_by_plate_no(plate)
        d = Q.driver_vehicle_plate_by_id(driver['id'])
        assert v["driver_id"] == driver["id"], f"车辆未绑定司机: {v}"
        assert d["vehicle_plate"] == plate, f"司机侧未同步车牌: {d}"
        vp.expect_row_contains(plate, driver["driver_name"])

        vp.unbind_driver(plate)
        v2 = Q.vehicle_driver_id_by_plate_no(plate)
        d2 = Q.driver_vehicle_plate_by_id(driver['id'])
        assert v2["driver_id"] is None, f"车辆未解绑司机: {v2}"
        assert d2["vehicle_plate"] in (None, ""), f"司机侧未同步解绑: {d2}"
    finally:
        reset_driver_vehicle(driver["id"])
        cleanup_vehicle_by_plate(plate)
