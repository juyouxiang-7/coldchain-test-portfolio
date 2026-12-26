"""关联兜底与守卫：空库存/状态兜底、无效外键 400、被引用仓库 409、运输中绑司机拒、司机有任务改离职拒、统计口径。"""
import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
"""关联兜底与守卫：空库存/状态兜底、无效外键 400、被引用仓库 409、运输中绑司机拒、司机有任务改离职拒、统计口径。"""

from utils import queries as Q
from utils.seed import (cleanup_goods_by_no, cleanup_order, cleanup_route_by_name,
                        cleanup_task_cascade, cleanup_vehicle_by_plate,
                        insert_pw_task)
from utils import seed as S

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def _u(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"

def test_relation_defaults_and_invalid_fk_guards():
    a = _admin()
    sup = Q.first_supplier_id()["id"]
    whs = Q.first_two_warehouse_ids()
    assert len(whs) >= 2, "缺少两个仓库种子"
    wh_a, wh_b = whs[0]["id"], whs[1]["id"]
    route = Q.first_route_id()
    vehicle = Q.first_vehicle_id()
    driver = Q.first_driver_id()
    assert route and vehicle and driver, "缺少路线/车辆/司机种子"

    goods_no = f"PWG{uuid.uuid4().hex[:8].upper()}"
    route_name = _u("PWGRT")
    order_no = _u("PWGPORD")
    plate = _u("PWGVEH")[:12]
    uname = f"pwfk{uuid.uuid4().hex[:7]}"
    try:
        # 1) 新增货物不传 stock → 兜底 0（不再 500）
        r = a.post("/goods/add", {"goodsNo": goods_no, "goodsName": "PW兜底货物",
                                  "goodsCategory": "水果", "supplierId": sup,
                                  "standardTemp": 4, "status": 1})
        assert r.code == 200, f"不传库存新增货物失败: {r}"
        g = Q.goods_id_stock_by_no(goods_no)
        assert g and g["stock"] == 0, f"库存未兜底为 0: {g}"

        # 2) 路线起/终点仓库不存在 → 400 且不落库；合法起止仓库持久化
        r = a.post("/route/add", {"routeName": route_name + "A", "startWarehouseId": 999999,
                                  "endWarehouseId": wh_b, "startPoint": "A点",
                                  "endPoint": "B点", "routeStatus": 1})
        assert r.code == 400 and "仓库" in r.msg, f"起点仓库不存在应 400: {r}"
        assert Q.count_route_by_name(route_name + 'A')["c"] == 0, "非法路线不应落库"
        r = a.post("/route/add", {"routeName": route_name + "B", "startWarehouseId": wh_a,
                                  "endWarehouseId": 999999, "startPoint": "A点",
                                  "endPoint": "B点", "routeStatus": 1})
        assert r.code == 400 and "仓库" in r.msg, f"终点仓库不存在应 400: {r}"
        r = a.post("/route/add", {"routeName": route_name, "startWarehouseId": wh_a,
                                  "endWarehouseId": wh_b, "startPoint": "A点",
                                  "endPoint": "B点", "routeStatus": 1})
        assert r.code == 200, f"合法路线新增失败: {r}"
        rt = Q.route_warehouses(route_name)
        assert rt and rt["start_warehouse_id"] == wh_a and rt["end_warehouse_id"] == wh_b, \
            f"起止仓库未落库: {rt}"

        # 3) 明细引用不存在商品 → 400 且不落库
        r = a.post("/purchase/add", {"orderNo": order_no, "supplierId": sup,
                                     "warehouseId": wh_a, "orderStatus": 0})
        assert r.code == 200, f"建单失败: {r}"
        r = a.post("/item/add", {"orderNo": order_no, "goodsId": 999999,
                                 "goodsNum": 1, "unitPrice": 10})
        assert r.code == 400 and "商品" in r.msg, f"商品不存在应 400: {r}"
        assert Q.count_order_item_by_order_no(order_no)["c"] == 0, "无效商品明细不应落库"

        # 4) 任务引用不存在通关司机/车辆 → 400 且不落库
        base = {"routeId": route["id"], "vehicleId": vehicle["id"], "driverId": driver["id"],
                "cargoType": _u("PWGC"), "requireTemp": 4,
                "planStartTime": "2026-12-01T00:00:00", "planEndTime": "2026-12-02T00:00:00"}
        ct1, ct2 = base["cargoType"] + "D", base["cargoType"] + "V"
        r = a.post("/task/add", {**base, "cargoType": ct1, "customsDriverId": 999999})
        assert r.code == 400 and "通关司机" in r.msg, f"通关司机不存在应 400: {r}"
        assert Q.count_task_by_cargo_type(ct1)["c"] == 0
        r = a.post("/task/add", {**base, "cargoType": ct2, "customsVehicleId": 999999})
        assert r.code == 400 and "通关车辆" in r.msg, f"通关车辆不存在应 400: {r}"
        assert Q.count_task_by_cargo_type(ct2)["c"] == 0

        # 5) 用户引用不存在角色 → 400 且不落库
        r = a.post("/user/add", {"username": uname, "password": "RulePwd@2026",
                                 "realName": "角色外键验证", "roleId": 999999})
        assert r.code == 400 and "角色" in r.msg, f"角色不存在应 400: {r}"
        assert Q.count_user_by_username(uname)["c"] == 0

        # 6) 新增车辆不传状态 → 兜底 0（空闲）
        r = a.post("/vehicle/add", {"plateNo": plate, "vehicleType": "冷藏车",
                                    "tempMin": -25, "tempMax": 10})
        assert r.code == 200, f"不传状态新增车辆失败: {r}"
        v = Q.vehicle_id_status_by_plate_no(plate)
        assert v and v["vehicle_status"] == 0, f"车辆状态未兜底为 0: {v}"

        # 7) /stat/all 统计口径与 DB 实时一致（刚有写操作，缓存已失效）
        st = a.get("/stat/all")
        assert st.code == 200, f"/stat/all 失败: {st}"
        d = st.data
        assert d["taskCount"] == Q.count_tasks_not_deleted()["c"], d
        assert d["goodsCount"] == Q.count_active_goods()["c"], d
        assert d["orderCount"] == Q.count_orders()["c"], d
        assert d["userCount"] == Q.count_users()["c"], d
    finally:
        cleanup_goods_by_no(goods_no)
        cleanup_route_by_name(route_name)
        cleanup_route_by_name(route_name + "A")
        cleanup_route_by_name(route_name + "B")
        cleanup_order(order_no)
        cleanup_vehicle_by_plate(plate)
        S.delete_user_by_username(uname)

def test_referenced_warehouse_409_and_in_transit_vehicle_bind_guard():
    a = _admin()
    wh = Q.unreferenced_warehouse_id()
    assert wh, "缺少未被路线引用的仓库"
    route_name = _u("PWGW")
    plate = _u("PWGV")[:12]
    try:
        # 被路线引用的仓库删除 → 409 且文案说明引用/约束，仓库仍在
        r = a.post("/route/add", {"routeName": route_name, "startWarehouseId": wh["id"],
                                  "endWarehouseId": wh["id"], "startPoint": "A点",
                                  "endPoint": "B点", "routeStatus": 1})
        assert r.code == 200, f"建引用路线失败: {r}"
        d = a.delete(f"/warehouse/{wh['id']}")
        assert d.code in (400, 409) and d.code != 200, f"被引用仓库删除应被拒: {d}"
        assert ("引用" in d.msg or "约束" in d.msg) and "【1】" in d.msg, \
            f"拒绝文案应含引用数量: {d.msg}"
        assert Q.count_warehouse_by_id(wh['id'])["c"] == 1, \
            "被引用仓库不应被删除"

        # 运输中车辆从车辆页绑司机 → 400「运输中」，driver_id 保持空
        r = a.post("/vehicle/add", {"plateNo": plate, "vehicleType": "冷藏车",
                                    "tempMin": -25, "tempMax": 10, "vehicleStatus": 0})
        assert r.code == 200, f"新增车辆失败: {r}"
        vid = Q.vehicle_id_by_plate_no(plate)["id"]
        drv = Q.any_free_active_driver()
        assert drv, "缺少未绑车的在职司机"
        r = a.put("/vehicle/update", {"id": vid, "plateNo": plate, "vehicleType": "冷藏车",
                                      "vehicleStatus": 1, "tempMin": -25, "tempMax": 10})
        assert r.code == 200, f"置车辆运输中失败: {r}"
        r = a.put("/vehicle/update", {"id": vid, "plateNo": plate, "vehicleType": "冷藏车",
                                      "vehicleStatus": 1, "driverId": drv["id"],
                                      "tempMin": -25, "tempMax": 10})
        assert r.code == 400 and "运输中" in r.msg, f"运输中车辆绑司机应被拒: {r}"
        assert Q.vehicle_driver_id_by_id(vid)["driver_id"] is None, \
            "被拒后车辆 driver_id 不应写入"
    finally:
        cleanup_route_by_name(route_name)
        cleanup_vehicle_by_plate(plate)

def test_driver_off_guard_when_has_ongoing_task():
    a = _admin()
    lic = _u("PWL")
    name = _u("PW司机")
    phone = "139" + str(int(uuid.uuid4().hex[:8], 16) % 100000000).zfill(8)
    task_no = _u("PWTG")
    remark = _u("PW司机守卫")
    try:
        r = a.post("/driver/add", {"driverName": name, "phone": phone, "licenseNo": lic,
                                   "licenseType": "B2", "age": 30, "drivingYears": 5,
                                   "nationality": "中国", "status": "active"})
        assert r.code == 200, f"新增司机失败: {r}"
        did = Q.driver_id_by_license_no(lic)["id"]
        row = next((x for x in (a.get("/driver/list").data or []) if x.get("id") == did), None)
        assert row, "司机列表中未找到新建司机"

        insert_pw_task(task_no, task_status=0, remark=remark, driver_id=did)
        payload = dict(row)
        payload["status"] = "off"
        r = a.put("/driver/update", payload)
        assert r.code == 400 and "未完成的任务" in r.msg, f"有进行中任务改离职应被拒: {r}"
        assert Q.driver_status_by_id(did)["status"] == "active", \
            "被拒后司机状态被改动"

        # 清理任务后同司机改 off 应成功（确认未过度收紧）
        cleanup_task_cascade(remark)
        r = a.put("/driver/update", payload)
        assert r.code == 200, f"无任务时改离职应成功: {r}"
        assert Q.driver_status_by_id(did)["status"] == "off"
    finally:
        cleanup_task_cascade(remark)
        S.delete_driver_by_license_no(lic)
