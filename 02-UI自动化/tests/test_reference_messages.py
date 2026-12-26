"""引用删除文案与计数（对齐 probe_d_class_guard D9~D11 / R4 文案对齐结论）：
被引用单据删除必须拒绝，且文案点名引用方与条数（采购订单/运输路线/运输任务/路线节点）。"""
import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
"""引用删除文案与计数（对齐 probe_d_class_guard D9~D11 / R4 文案对齐结论）：
被引用单据删除必须拒绝，且文案点名引用方与条数（采购订单/运输路线/运输任务/路线节点）。"""

from utils import queries as Q
from utils.seed import (cleanup_node_by_code, cleanup_order, cleanup_route_by_name,
                        cleanup_task_cascade, cleanup_warehouse_by_name, insert_pw_task)
from utils import seed as S

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def _u(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:7].upper()}"

def test_referenced_delete_messages_name_referrer_and_counts():
    a = _admin()
    wh_name = _u("PWREFWH")
    route_name = _u("PWREFRT")
    route2_name = _u("PWREFRN")
    node_code = _u("PWREFND")
    task_no = _u("PWREFT")
    order_no = _u("PWREFO")
    remark = _u("PWREF-T")
    wh_id = rt_id = rt2_id = nd_id = None
    try:
        # 种子仓库（做路线起止点）
        wh0 = Q.first_warehouse_id()
        assert wh0, "缺少仓库种子"

        # ---- 1) 仓库同时被「1 张采购订单 + 1 条运输路线」引用 ----
        r = a.post("/warehouse/add", {"warehouseName": wh_name, "warehouseType": "冷链仓",
                                      "address": "PW引用地址", "contactPerson": "PW",
                                      "phone": "13800000000", "capacity": 10, "status": 1})
        assert r.code == 200, f"造数仓库失败: {r}"
        wh_id = Q.warehouse_id_by_name(wh_name)["id"]

        r = a.post("/purchase/add", {"orderNo": order_no, "supplierId": 1,
                                     "warehouseId": wh_id, "orderStatus": 0})
        assert r.code == 200, f"造数采购单失败: {r}"
        r = a.post("/route/add", {"routeName": route_name, "startWarehouseId": wh_id,
                                  "endWarehouseId": wh_id, "startPoint": "A点",
                                  "endPoint": "B点", "routeStatus": 1})
        assert r.code == 200, f"造数路线失败: {r}"
        rt_id = Q.route_id_by_name(route_name)["id"]

        d = a.delete(f"/warehouse/{wh_id}")
        assert d.code == 400 and "无法删除" in d.msg, f"被引用仓库删除应 400: {d}"
        assert "【1】张采购订单" in d.msg and "【1】条运输路线" in d.msg, \
            f"仓库被拒文案应点名引用方与数量: {d.msg}"
        assert Q.count_warehouse_by_id(wh_id)["c"] == 1, \
            "被拒后仓库不应被删"

        # ---- 2) 路线被 1 个运输任务引用 → 文案点名「运输任务」 ----
        insert_pw_task(task_no, remark=remark, route_id=rt_id)
        d = a.delete(f"/route/{rt_id}")
        assert d.code == 400 and "无法删除" in d.msg, f"被任务引用路线删除应 400: {d}"
        assert "【1】个运输任务" in d.msg, f"路线被拒文案应点名运输任务与数量: {d.msg}"
        assert Q.count_route_by_id(rt_id)["c"] == 1, \
            "被拒后路线不应被删"

        # ---- 3) 节点被 1 条路线引用（transport_route_node） ----
        r = a.post("/logisticsNode/add", {"nodeCode": node_code, "nodeName": _u("PW引用节点"),
                                          "nodeType": "中转站", "address": "PW地址",
                                          "contactPerson": "PW", "phone": "1", "status": 1})
        assert r.code == 200, f"造数节点失败: {r}"
        nd_id = Q.node_id_by_code(node_code)["id"]
        r = a.post("/route/add", {"routeName": route2_name, "startWarehouseId": wh0["id"],
                                  "endWarehouseId": wh0["id"], "startPoint": "C点",
                                  "endPoint": "D点", "routeStatus": 1})
        assert r.code == 200, f"造数第二条路线失败: {r}"
        rt2_id = Q.route_id_by_name(route2_name)["id"]
        S.insert_route_node(rt2_id, nd_id)

        d = a.delete(f"/route/{rt2_id}")
        assert d.code == 400 and "【1】个路线节点" in d.msg and "运输任务" not in d.msg, \
            f"仅被节点关联的路线应只点名路线节点: {d.msg}"
        assert Q.count_route_by_id(rt2_id)["c"] == 1

        d = a.delete(f"/logisticsNode/{nd_id}")
        assert d.code == 400 and "无法删除" in d.msg, f"被路线引用节点删除应 400: {d}"
        assert "【1】条运输路线" in d.msg, f"节点被拒文案应点名运输路线与数量: {d.msg}"
        assert Q.count_node_by_id(nd_id)["c"] == 1, \
            "被拒后节点不应被删"
    finally:
        cleanup_task_cascade(remark)
        S.delete_order_item_by_order_no(order_no)
        cleanup_order(order_no)
        S.delete_route_node_by_node_id(nd_id)
        cleanup_route_by_name(route2_name)
        cleanup_node_by_code(node_code)
        cleanup_route_by_name(route_name)
        cleanup_warehouse_by_name(wh_name)
