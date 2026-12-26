"""司机↔车辆双向绑定矩阵：司机页绑车/换绑/可用标签、车辆页绑/换绑/解绑/候选过滤、绑定流水。"""
import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
from pages.backend import DriverPage, VehiclePage
from playwright.sync_api import expect
"""司机↔车辆双向绑定矩阵：司机页绑车/换绑/可用标签、车辆页绑/换绑/解绑/候选过滤、绑定流水。"""

from utils import queries as Q
from utils.seed import cleanup_binding_logs, cleanup_vehicle_by_plate
from utils import seed as S

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def _mk_driver(a, status="active"):
    name = f"PW绑{uuid.uuid4().hex[:5]}"
    lic = f"PWB{uuid.uuid4().hex[:8].upper()}"
    phone = "138" + str(int(uuid.uuid4().hex[:8], 16) % 100000000).zfill(8)
    r = a.post("/driver/add", {"driverName": name, "phone": phone, "licenseNo": lic,
                               "licenseType": "B2", "age": 30, "drivingYears": 5,
                               "nationality": "中国", "status": status})
    assert r.code == 200, f"造司机失败: {r}"
    return {"id": Q.driver_id_by_license_no(lic)["id"],
            "name": name, "license": lic}

def _mk_vehicle(a, status=0):
    plate = f"PWB{uuid.uuid4().hex[:8].upper()}"
    r = a.post("/vehicle/add", {"plateNo": plate, "vehicleType": "冷藏车",
                                "tempMin": -25, "tempMax": 10, "vehicleStatus": status})
    assert r.code == 200, f"造车辆失败: {r}"
    return {"id": Q.vehicle_id_by_plate_no(plate)["id"], "plate": plate}

def _cleanup(drivers, vehicles):
    for v in vehicles:
        cleanup_vehicle_by_plate(v["plate"])
    for d in drivers:
        cleanup_binding_logs(driver_id=d["id"])
        S.delete_driver_by_id(d['id'])

def test_driver_page_bind_rebind_and_vehicle_option_labels(admin_page):
    """司机页编辑弹窗：可用/已占用/运输中不可绑标签 + 绑车/换绑三处一致 + 绑定流水"""
    a = _admin()
    drv, other = _mk_driver(a), _mk_driver(a)
    v1, v2 = _mk_vehicle(a, 0), _mk_vehicle(a, 0)
    v_busy, v_transit = _mk_vehicle(a, 0), _mk_vehicle(a, 1)
    vehicles = [v1, v2, v_busy, v_transit]
    try:
        # 造占用：另一名司机绑到 v_busy（走司机侧接口，DataSync 双向同步）
        row = next(dict(x) for x in a.get("/driver/list").data if x["id"] == other["id"])
        row["vehiclePlate"] = v_busy["plate"]
        r = a.put("/driver/update", row)
        assert r.code == 200, f"占用车辆前置绑定失败: {r}"
        assert Q.vehicle_driver_id_by_id(v_busy['id'])["driver_id"] == other["id"]

        dp = DriverPage(admin_page).open()
        modal, opts = dp.edit_vehicle_options(drv["name"])
        by_plate = {o["value"]: o for o in opts}
        assert v1["plate"] in by_plate, f"可用车辆未出现在下拉: {v1['plate']}"
        assert "可用" in by_plate[v1["plate"]]["text"] and not by_plate[v1["plate"]]["disabled"], \
            f"空闲车应标可用: {by_plate[v1['plate']]}"
        assert "已占用" in by_plate[v_busy["plate"]]["text"] and by_plate[v_busy["plate"]]["disabled"], \
            f"被占用车应禁用并标已占用: {by_plate[v_busy['plate']]}"
        assert ("运输中" in by_plate[v_transit["plate"]]["text"]
                and "不可绑" in by_plate[v_transit["plate"]]["text"]
                and by_plate[v_transit["plate"]]["disabled"]), \
            f"运输中车辆应不可绑: {by_plate[v_transit['plate']]}"
        dp.close_modal()

        # 第一次绑定 v1：车辆 driver_id、司机 vehicle_plate、列表展示三处一致
        dp.edit_bind_vehicle(drv["name"], v1["plate"])
        assert Q.vehicle_driver_id_by_id(v1['id'])["driver_id"] == drv["id"], \
            "车辆侧 driver_id 未写入"
        assert Q.driver_vehicle_plate_by_id(drv['id'])["vehicle_plate"] == v1["plate"], \
            "司机侧 vehicle_plate 未写入"
        expect(dp.row(drv["name"])).to_contain_text(v1["plate"])

        # 换绑 v2：旧车 driver_id 清空、新车 driver_id 写入、司机 plate 更新为 v2
        dp.edit_bind_vehicle(drv["name"], v2["plate"])
        assert Q.vehicle_driver_id_by_id(v1['id'])["driver_id"] is None, \
            "换绑后旧车 driver_id 未清空"
        assert Q.vehicle_driver_id_by_id(v2['id'])["driver_id"] == drv["id"], \
            "换绑后新车 driver_id 未写入"
        assert Q.driver_vehicle_plate_by_id(drv['id'])["vehicle_plate"] == v2["plate"]

        # 绑定流水：至少 BIND/CHANGE 两条记录，且 /bindingLog 可按司机检索
        logs = Q.binding_actions_by_driver(drv['id'])
        assert len(logs) >= 2 and {x["vehicle_plate"] for x in logs} >= {v1["plate"], v2["plate"]}, \
            f"绑定流水不完整: {logs}"
        bl = a.get("/bindingLog/list", params={"driverId": drv["id"]})
        assert bl.code == 200 and len(bl.data or []) >= 2, f"绑定流水接口不符: {bl}"
    finally:
        _cleanup([drv, other], vehicles)

def test_vehicle_page_bind_rebind_unbind_and_driver_candidates(admin_page):
    """车辆页绑定弹窗：候选仅在职未绑车司机、当前绑定标记；绑/换绑/解绑三处同步 + 流水"""
    a = _admin()
    d1, d2, d_off = _mk_driver(a), _mk_driver(a), _mk_driver(a, status="off")
    veh = _mk_vehicle(a, 0)
    try:
        vp = VehiclePage(admin_page).open()
        panel, sel, opts = vp.bind_options(veh["plate"])
        assert "当前未绑定司机" in panel.inner_text(), "初始应显示当前未绑定司机"
        assert any(d1["name"] in o for o in opts) and any(d2["name"] in o for o in opts), \
            f"在职未绑车司机应在候选中: {opts}"
        assert not any(d_off["name"] in o for o in opts), f"离职司机不应出现在候选: {opts}"
        vp.close_bind_panel(panel)

        # 绑定 d1
        vp.bind_driver(veh["plate"], d1["id"])
        assert Q.vehicle_driver_id_by_id(veh['id'])["driver_id"] == d1["id"]
        assert Q.driver_vehicle_plate_by_id(d1['id'])["vehicle_plate"] == veh["plate"]
        assert Q.vehicle_driver_id_by_id(veh['id'])["driver_id"] != d2["id"]

        # 重开弹窗：显示当前绑定 d1，候选中 d1 带（当前）标记
        panel2, sel2, opts2 = vp.bind_options(veh["plate"])
        assert f"当前绑定：{d1['name']}" in panel2.inner_text(), \
            f"绑定后当前绑定提示不符: {panel2.inner_text()[:80]}"
        assert any(d1["name"] in o and "（当前）" in o for o in opts2), \
            f"当前绑定司机应带（当前）标记: {opts2}"
        vp.close_bind_panel(panel2)

        # 换绑 d2：旧司机 plate 清空、新司机 plate 写入、车辆 driver_id 更新
        vp.bind_driver(veh["plate"], d2["id"])
        assert Q.vehicle_driver_id_by_id(veh['id'])["driver_id"] == d2["id"]
        assert Q.driver_vehicle_plate_by_id(d1['id'])["vehicle_plate"] in (None, ""), \
            "换绑后旧司机车牌未清空"
        assert Q.driver_vehicle_plate_by_id(d2['id'])["vehicle_plate"] == veh["plate"]

        # 解绑：司机侧 plate 清空，车辆 driver_id 置空
        vp.unbind_driver(veh["plate"])
        assert Q.vehicle_driver_id_by_id(veh['id'])["driver_id"] is None
        assert Q.driver_vehicle_plate_by_id(d2['id'])["vehicle_plate"] in (None, "")

        # 绑定流水按车牌查询至少含 BIND/CHANGE/UNBIND
        logs = Q.binding_actions_by_plate(veh['plate'])
        acts = {x["action"] for x in logs}
        assert {"BIND", "CHANGE", "UNBIND"} <= acts, f"绑定流水动作不全: {logs}"
        bl = a.get("/bindingLog/list", params={"vehiclePlate": veh["plate"]})
        assert bl.code == 200 and len(bl.data or []) >= 3, f"按车牌查流水不符: {bl}"
    finally:
        _cleanup([d1, d2, d_off], [veh])
