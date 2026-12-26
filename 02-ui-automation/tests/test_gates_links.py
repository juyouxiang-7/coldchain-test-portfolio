"""签收前置门禁 + 车辆状态联动 + 被引用商品删除拦截（对齐 probe_chain_e2e / verify_bug87 / verify_bug125 已执行结论）。"""
import uuid

from config import (DRIVER_PASSWORD, DRIVER_USERNAME, LOGIN_PASSWORD,
                    LOGIN_USERNAME)
from pages.api import ApiSession
"""签收前置门禁 + 车辆状态联动 + 被引用商品删除拦截（对齐 probe_chain_e2e / verify_bug87 / verify_bug125 已执行结论）。"""

from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_declaration_by_no,
                        cleanup_goods_by_no, cleanup_order,
                        cleanup_task_cascade, insert_pw_declaration,
                        insert_pw_order, insert_pw_task, register_customer)
from utils import seed as S

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def _new_vehicle(plate):
    S.insert_probe_vehicle(plate)
    return Q.vehicle_id_by_plate_no(plate)["id"]

def _task_update_payload(tid):
    row = Q.task_by_id(tid)
    payload = {"id": row["id"], "routeId": row["route_id"], "vehicleId": row["vehicle_id"],
               "driverId": row["driver_id"], "cargoType": row["cargo_type"]}
    if row["order_no"]:
        payload["orderNo"] = row["order_no"]
    return payload

def test_task_completion_and_receive_gates():
    """门禁：无报关单/未放行/受阻不得完成；任务未全部完成不得确认收货"""
    suffix = uuid.uuid4().hex[:7].upper()
    plate = f"PWGATE{suffix[:6]}"
    remark, task_no = f"PW门禁-任务-{suffix}", f"PWGT-{suffix}"
    order_no, decl_no = f"PWGATE-O-{suffix}", f"CNPWG{suffix}"
    uname = None
    vid = _new_vehicle(plate)
    admin = _admin()
    try:
        # ---- 任务完成门禁：报关单状态三态 ----
        insert_pw_order(order_no, order_status=1, payment_status=1, remark=f"PW门禁-订单-{suffix}")
        insert_pw_task(task_no, task_status=1, remark=remark, vehicle_id=vid,
                       driver_id=1, order_no=order_no)
        tid = Q.task_id_by_no(task_no)["id"]
        base = _task_update_payload(tid)

        r = admin.put("/task/update", {**base, "taskStatus": 2})
        assert r.code == 400 and "订单无报关单" in r.msg, \
            f"无报关单时任务完成应被拦: {r}"
        assert Q.task_status_by_id(tid)["s"] == 1

        insert_pw_declaration(order_no, decl_no, customs_status=0)
        did = Q.declaration_id_by_no(decl_no)["id"]
        r = admin.put("/task/update", {**base, "taskStatus": 2})
        assert r.code == 400 and "通关未放行" in r.msg, f"待报关时任务完成应被拦: {r}"
        assert Q.task_status_by_id(tid)["s"] == 1

        S.update_declaration_customs_status(3, did)
        r = admin.put("/task/update", {**base, "taskStatus": 2})
        assert r.code == 400 and "报关受阻" in r.msg, f"报关受阻时任务完成应被拦: {r}"
        assert Q.task_status_by_id(tid)["s"] == 1

        S.update_declaration_customs_status(2, did)
        r = admin.put("/task/update", {**base, "taskStatus": 2})
        assert r.code == 200, f"放行后任务完成应允许: {r}"
        assert Q.task_status_by_id(tid)["s"] == 2

        # ---- 确认收货门禁：任务未全部完成不得签收 ----
        uname, upwd = register_customer()
        cust = Q.customer_id_by_username(uname)["id"]
        order_no2 = f"PWGATE-R-{suffix}"
        remark2, task_no2 = f"PW门禁-收货-{suffix}", f"PWGR-{suffix}"
        insert_pw_order(order_no2, order_status=2, payment_status=1, remark="PW门禁-收货",
                        customer_id=cust)
        oid = Q.order_id_by_no(order_no2)["id"]
        insert_pw_task(task_no2, task_status=1, remark=remark2, vehicle_id=vid,
                       driver_id=1, order_no=order_no2)

        cus = ApiSession().login_h5("customer", uname, upwd)
        r = cus.receive_order(oid)
        assert r.code == 400 and "运输任务尚未全部完成" in r.msg, \
            f"任务未完成时确认收货应被拦: {r}"
        assert Q.order_status_short_by_id(oid)["s"] == 2, \
            "收货被拒后订单状态不应变化"

        S.update_task_status_by_no(2, task_no2)
        r = cus.receive_order(oid)
        assert r.code == 200, f"任务全部完成后确认收货应成功: {r}"
        assert Q.order_status_short_by_id(oid)["s"] == 3, \
            "收货成功后订单应变为已签收(3)"
    finally:
        cleanup_task_cascade(remark)
        cleanup_task_cascade(remark2)
        cleanup_declaration_by_no(decl_no)
        cleanup_order(order_no)
        if uname:
            cleanup_customer(uname)
        cleanup_order(f"PWGATE-R-{suffix}")
        S.delete_vehicle_by_id(vid)

def test_vehicle_status_linkage():
    """车辆状态与任务生命周期联动：出发→在途、到达→空闲、取消→空闲、同车多任务不误释放"""
    suffix = uuid.uuid4().hex[:7].upper()
    plate = f"PWLINK{suffix[:6]}"
    vid = _new_vehicle(plate)
    remarks = [f"PW联动-{suffix}-{i}" for i in range(4)]
    admin = _admin()
    drv = ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)
    try:
        def add_task(i, status):
            task_no = f"PWVL-{suffix}-{i}"
            insert_pw_task(task_no, task_status=status, remark=remarks[i],
                           vehicle_id=vid, driver_id=1)
            return Q.task_id_by_no(task_no)["id"]

        def vstat():
            return Q.vehicle_status_by_id(vid)["s"]

        # 1) 出发→在途，到达→空闲
        t1 = add_task(0, 0)
        r = drv.driver_depart(t1)
        assert r.code == 200 and vstat() == 1, f"出发后车辆应为在途(1): {r} v={vstat()}"
        r = drv.driver_arrive(t1)
        assert r.code == 200 and vstat() == 0, f"到达后车辆应为空闲(0): {r} v={vstat()}"

        # 2) 运输中任务取消 → 空闲
        t2 = add_task(1, 1)
        r = admin.put("/task/update", {**_task_update_payload(t2), "taskStatus": 3})
        assert r.code == 200, f"取消运输中任务失败: {r}"
        assert vstat() == 0, f"任务取消后车辆应空闲(0)，实际 {vstat()}"

        # 3) 同车两个进行中任务：取消一个不释放车辆，全部结束才空闲
        t3, t4 = add_task(2, 0), add_task(3, 0)
        S.update_vehicle_status(1, vid)
        r = admin.put("/task/update", {**_task_update_payload(t3), "taskStatus": 3})
        assert r.code == 200 and vstat() == 1, \
            f"同车仍有其他进行中任务时不应释放车辆: {r} v={vstat()}"
        r = admin.put("/task/update", {**_task_update_payload(t4), "taskStatus": 3})
        assert r.code == 200 and vstat() == 0, \
            f"同车任务全部结束后车辆应空闲(0): {r} v={vstat()}"
    finally:
        for rm in remarks:
            cleanup_task_cascade(rm)
        S.delete_vehicle_by_id(vid)

def test_goods_delete_blocked_when_referenced():
    """被采购明细引用的商品删除 → 400 且文案条数与 DB 一致、不软删；无引用商品可正常删除"""
    suffix = uuid.uuid4().hex[:6].upper()
    no_ref, no_free = f"PWGREF-{suffix}", f"PWGFREE-{suffix}"
    order_no = f"PWGREF-O-{suffix}"
    admin = _admin()
    try:
        r = admin.post("/goods/add", {"goodsNo": no_ref, "goodsName": f"PW被引用货-{suffix}",
                                      "goodsCategory": "水果", "supplierId": 1,
                                      "standardTemp": 4, "unit": "箱", "price": 10,
                                      "stock": 5, "status": 1})
        assert r.code == 200, f"造数被引用商品失败: {r}"
        gid = Q.goods_id_by_no(no_ref)["id"]
        insert_pw_order(order_no, order_status=0, remark="PW商品引用拦截")
        r = admin.post("/item/add", {"orderNo": order_no, "goodsId": gid,
                                     "goodsNum": 1, "unitPrice": 10})
        assert r.code == 200, f"造数采购明细失败: {r}"
        ref_cnt = Q.count_order_item_by_goods_id(gid)["c"]
        assert ref_cnt == 1, f"前置：应恰有 1 条明细引用: {ref_cnt}"

        r = admin.delete(f"/goods/{gid}")
        assert r.code == 400 and f"【{ref_cnt}】" in r.msg and "采购明细" in r.msg, \
            f"被引用商品删除应被拦且文案带引用数: {r}"
        assert Q.goods_deleted_by_id(gid)["deleted"] == 0, \
            "被引用商品不应被软删"

        r = admin.post("/goods/add", {"goodsNo": no_free, "goodsName": f"PW无引用货-{suffix}",
                                      "goodsCategory": "水果", "supplierId": 1,
                                      "standardTemp": 4, "unit": "箱", "price": 10,
                                      "stock": 5, "status": 1})
        assert r.code == 200, f"造数无引用商品失败: {r}"
        free_id = Q.goods_id_by_no(no_free)["id"]
        r = admin.delete(f"/goods/{free_id}")
        assert r.code == 200 and Q.goods_deleted_by_id(free_id)["deleted"] == 1, \
            f"无引用商品应正常软删: {r}"
    finally:
        cleanup_order(order_no)
        cleanup_goods_by_no(no_ref)
        cleanup_goods_by_no(no_free)
