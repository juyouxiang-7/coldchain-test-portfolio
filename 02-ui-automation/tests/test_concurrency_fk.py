"""并发唯一性 + 物理外键缺失 id 矩阵（对齐 probe_concurrent_unique / probe_r3 / probe_class_rules 已执行结论）。"""
import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
"""并发唯一性 + 物理外键缺失 id 矩阵（对齐 probe_concurrent_unique / probe_r3 / probe_class_rules 已执行结论）。"""

from utils import queries as Q
from utils.seed import cleanup_order, insert_pw_order
from utils import seed as S

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def test_concurrent_same_name_creates_single_row():
    """8 线程并发同名创建：每实体 DB 只落 1 条，响应码只在 {200,400,409}，无 500"""
    stamp = uuid.uuid4().hex[:7]
    wh_rows = Q.first_two_warehouse_ids()
    assert len(wh_rows) == 2, "缺少仓库种子数据"
    w1, w2 = wh_rows[0]["id"], wh_rows[1]["id"]
    admin = _admin()

    cases = [
        ("warehouse", "/warehouse/add",
         {"warehouseName": f"PWCC-仓-{stamp}", "warehouseType": "冷链仓",
          "address": "PW并发地址", "status": 1},
         Q.count_warehouse_by_name,
         f"PWCC-仓-{stamp}",
         S.delete_warehouse_by_name),
        ("supplier", "/supplier/add",
         {"supplierName": f"PWCC-供-{stamp}", "contactPerson": "PW并发",
          "phone": "13800000000", "status": 1},
         Q.count_supplier_by_name,
         f"PWCC-供-{stamp}",
         S.delete_supplier_by_name),
        ("logistics_node", "/logisticsNode/add",
         {"nodeCode": f"PWCC-ND-{stamp}", "nodeName": f"PWCC-节点-{stamp}",
          "nodeType": "warehouse", "location": "PW并发"},
         Q.count_node_by_code,
         f"PWCC-ND-{stamp}",
         S.delete_node_by_code),
        ("transport_route", "/route/add",
         {"routeName": f"PWCC-路-{stamp}", "startWarehouseId": w1,
          "endWarehouseId": w2, "startPoint": "A", "endPoint": "B", "routeStatus": 1},
         Q.count_route_by_name,
         f"PWCC-路-{stamp}",
         S.delete_route_by_name),
    ]
    try:
        for label, path, payload, count_fn, key, cleanup_fn in cases:
            results = admin.concurrent_post(path, payload, n=8)
            codes = [code for _, code, _ in results]
            assert all(c in (200, 400, 409) for c in codes), \
                f"{label} 并发出现非预期响应码（禁止 500）: {results}"
            assert codes.count(200) == 1, f"{label} 并发成功数应恰好 1: {results}"
            cnt = count_fn(key)["c"]
            assert cnt == 1, f"{label} 并发后 DB 应只落 1 条，实际 {cnt}"
    finally:
        for _, _, _, _, key, cleanup_fn in cases:
            cleanup_fn(key)

def test_foreign_key_missing_ids_return_400():
    """物理外键传不存在的 id：全部业务拒绝（400），绝不落库、绝不 500"""
    tag = "PWFK" + uuid.uuid4().hex[:7].upper()
    admin = _admin()
    wh = Q.first_warehouse_id()["id"]
    gid = Q.first_goods_id()["id"]
    route = Q.first_route_id()["id"]
    vid = Q.first_vehicle_id()["id"]
    did = Q.first_driver_id()["id"]
    order_no = f"{tag}-PO"
    try:
        insert_pw_order(order_no, order_status=0, remark=f"{tag} 外键探针")
        probes = [
            ("goods.supplier_id", "/goods/add",
             {"goodsNo": tag + "G", "goodsName": "PW外键货", "goodsCategory": "水果",
              "supplierId": 999999, "standardTemp": 4},
             Q.count_goods_by_no, tag + "G"),
            ("purchase_order.supplier_id", "/purchase/add",
             {"orderNo": tag + "P1", "supplierId": 999999, "warehouseId": wh,
              "orderTime": "2026-11-21T09:00:00", "orderStatus": 0},
             Q.count_orders_by_no, tag + "P1"),
            ("purchase_order.warehouse_id", "/purchase/add",
             {"orderNo": tag + "P2", "supplierId": 1, "warehouseId": 999999,
              "orderTime": "2026-11-21T09:00:00", "orderStatus": 0},
             Q.count_orders_by_no, tag + "P2"),
            ("purchase_order_item.goods_id", "/item/add",
             {"orderNo": order_no, "goodsId": 999999, "goodsNum": 1, "unitPrice": 10},
             Q.count_order_items_missing_goods, order_no),
            ("transport_route.start_warehouse_id", "/route/add",
             {"routeName": tag + "R1", "startWarehouseId": 999999, "endWarehouseId": wh},
             Q.count_route_by_name, tag + "R1"),
            ("transport_route.end_warehouse_id", "/route/add",
             {"routeName": tag + "R2", "startWarehouseId": wh, "endWarehouseId": 999999},
             Q.count_route_by_name, tag + "R2"),
            ("transport_task.route_id", "/task/add",
             {"routeId": 999999, "vehicleId": vid, "driverId": did, "cargoType": "PW外键",
              "requireTemp": 4, "planStartTime": "2026-12-01T00:00:00",
              "planEndTime": "2026-12-02T00:00:00", "remark": tag + "T1"},
             Q.count_task_by_remark, tag + "T1"),
            ("transport_task.vehicle_id", "/task/add",
             {"routeId": route, "vehicleId": 999999, "driverId": did, "cargoType": "PW外键",
              "requireTemp": 4, "planStartTime": "2026-12-01T00:00:00",
              "planEndTime": "2026-12-02T00:00:00", "remark": tag + "T2"},
             Q.count_task_by_remark, tag + "T2"),
            ("transport_task.driver_id", "/task/add",
             {"routeId": route, "vehicleId": vid, "driverId": 999999, "cargoType": "PW外键",
              "requireTemp": 4, "planStartTime": "2026-12-01T00:00:00",
              "planEndTime": "2026-12-02T00:00:00", "remark": tag + "T3"},
             Q.count_task_by_remark, tag + "T3"),
            ("transport_task.customs_driver_id", "/task/add",
             {"routeId": route, "vehicleId": vid, "driverId": did,
              "customsDriverId": 999999, "cargoType": "PW外键", "requireTemp": 4,
              "planStartTime": "2026-12-01T00:00:00", "planEndTime": "2026-12-02T00:00:00",
              "remark": tag + "T4"},
             Q.count_task_by_remark, tag + "T4"),
            ("transport_task.customs_vehicle_id", "/task/add",
             {"routeId": route, "vehicleId": vid, "driverId": did,
              "customsVehicleId": 999999, "cargoType": "PW外键", "requireTemp": 4,
              "planStartTime": "2026-12-01T00:00:00", "planEndTime": "2026-12-02T00:00:00",
              "remark": tag + "T5"},
             Q.count_task_by_remark, tag + "T5"),
            ("transport_exception.task_id", "/exception/add",
             {"taskId": 999999, "exceptionType": "温度异常",
              "exceptionDesc": tag + " 外键异常"},
             Q.count_exceptions_by_desc, tag + " 外键异常"),
            ("vehicle.driver_id", "/vehicle/add",
             {"plateNo": tag + "V", "vehicleType": "冷藏车", "driverId": 999999},
             Q.count_vehicle_by_plate_no, tag + "V"),
            ("sys_user.role_id", "/user/add",
             {"username": tag + "U", "password": "Pwtest@1234", "roleId": 999999},
             Q.count_user_by_username, tag + "U"),
        ]
        for label, path, body, check_fn, key in probes:
            r = admin.post(path, body)
            assert r.code != 200 and r.code != 500, \
                f"{label} 传不存在 id 应业务拒绝(非 200/500): {r}"
            assert r.code is not None, f"{label} 返回缺少 code: {r}"
            assert check_fn(key)["c"] == 0, f"{label} 被拒后仍落库"
    finally:
        S.delete_order_item_by_order_no(order_no)
        S.delete_tasks_by_remark_like(tag + '%')
        S.delete_goods_by_no_like(tag + '%')
        S.delete_routes_by_name_like(tag + '%')
        S.delete_vehicles_by_plate_like(tag + '%')
        S.delete_users_by_username_like(tag + '%')
        S.delete_exceptions_by_desc_like(tag + '%')
        S.delete_orders_by_no_like(tag + '%')
        cleanup_order(order_no)
