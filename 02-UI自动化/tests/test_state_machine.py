"""四类单据状态机矩阵（对齐 08-脚本/probe_b_class_statemachine 已执行结论）。

任务 / 采购单 / 报关单 / 异常单的合法与非法流转逐条断言：合法必须 200 且 DB 落地，
非法必须 400 且 DB 保持不变（防「返回 400 但已落库」）。
"""
import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
"""四类单据状态机矩阵（对齐 08-脚本/probe_b_class_statemachine 已执行结论）。

任务 / 采购单 / 报关单 / 异常单的合法与非法流转逐条断言：合法必须 200 且 DB 落地，
非法必须 400 且 DB 保持不变（防「返回 400 但已落库」）。
"""

from utils import queries as Q
from utils.seed import (cleanup_declaration_by_no, cleanup_order,
                        cleanup_task_cascade, insert_pw_declaration,
                        insert_pw_order, insert_pw_task)
from utils import seed as S

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def _own_vehicle(plate):
    """新建一辆专属车辆，避免任务联动改到种子车辆状态"""
    S.insert_probe_vehicle(plate)
    return Q.vehicle_id_by_plate_no(plate)["id"]

def test_task_state_machine_matrix():
    """任务 0/1/2/3：0→1、1→2 允许；2→0、3→1、2→3、0→2 拒绝且 DB 不变"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no, remark, plate = f"PWTSM-{suffix}", f"PW状态机-任务-{suffix}", f"PWSM{suffix[:6]}"
    vid = None
    try:
        vid = _own_vehicle(plate)
        insert_pw_task(task_no, vehicle_id=vid, task_status=0, remark=remark)
        row = Q.task_by_no(task_no)
        tid = row["id"]
        api = _admin()
        base = {"id": tid, "routeId": row["route_id"], "vehicleId": row["vehicle_id"],
                "driverId": row["driver_id"], "cargoType": row["cargo_type"]}

        def flow(frm, to):
            S.update_task_status(frm, tid)
            r = api.put("/task/update", {**base, "taskStatus": to})
            now = Q.task_status_by_id(tid)["s"]
            return r, now

        r, now = flow(0, 1)
        assert r.code == 200 and now == 1, f"0→1 应允许: {r} DB={now}"
        r, now = flow(1, 2)
        assert r.code == 200 and now == 2, f"1→2 应允许: {r} DB={now}"

        for frm, to, label in [(2, 0, "终态不可回退"), (3, 1, "已取消不可复活"),
                               (2, 3, "终态之间不可变"), (0, 2, "禁止跳级")]:
            r, now = flow(frm, to)
            assert r.code == 400 and now == frm, \
                f"{frm}→{to} 应拒绝({label}): code={r.code} DB={now} msg={r.msg}"
            assert "非法状态流转" in r.msg, f"{frm}→{to} 拒绝文案应说明非法流转: {r.msg}"
    finally:
        cleanup_task_cascade(remark)
        if vid:
            S.delete_vehicle_by_id(vid)

def test_purchase_order_state_machine_matrix():
    """采购单 4→0、3→0 拒绝；2→1（任务取消回退）、0→4（直接取消）允许"""
    suffix = uuid.uuid4().hex[:8].upper()
    order_no, remark = f"PWPSM-{suffix}", f"PW状态机-采购-{suffix}"
    try:
        insert_pw_order(order_no, order_status=0, remark=remark)
        pid = Q.order_id_by_no(order_no)["id"]
        api = _admin()

        def flow(frm, to):
            S.update_order_status(frm, pid)
            r = api.put("/purchase/update", {"id": pid, "orderStatus": to})
            now = Q.order_status_short_by_id(pid)["s"]
            return r, now

        for frm, to, label in [(4, 0, "已取消不得回到待确认"), (3, 0, "已签收不得回到待确认")]:
            r, now = flow(frm, to)
            assert r.code == 400 and now == frm, \
                f"{frm}→{to} 应拒绝({label}): {r} DB={now}"
            assert "非法状态流转" in r.msg, f"{frm}→{to} 文案不符: {r.msg}"

        r, now = flow(2, 1)
        assert r.code == 200 and now == 1, f"2→1（任务取消回退）应允许: {r} DB={now}"
        r, now = flow(0, 4)
        assert r.code == 200 and now == 4, f"0→4（待确认直接取消）应允许: {r} DB={now}"
    finally:
        cleanup_order(order_no)

def test_customs_state_machine_two_entries():
    """报关单双入口状态机：0→1→2、0/1→3、3→0 允许；0→2、2→1、2→0 及 0→3 无原因拒绝"""
    suffix = uuid.uuid4().hex[:8].upper()
    order_no, decl_no = f"PWCSM-{suffix}", f"CNPWSM{suffix}"
    try:
        insert_pw_order(order_no, order_status=0, remark="PW状态机-报关")
        insert_pw_declaration(order_no, decl_no, customs_status=0)
        did = Q.declaration_id_by_no(decl_no)["id"]
        admin = _admin()
        h5 = ApiSession().login_h5("customs", LOGIN_USERNAME, LOGIN_PASSWORD)

        def now():
            return Q.declaration_customs_status_by_id(did)["s"]

        def admin_flow(frm, to):
            S.update_declaration_customs_status(frm, did)
            r = admin.put("/customs/update", {"id": did, "customsStatus": to,
                                               "orderNo": order_no})
            return r, now()

        def h5_flow(frm, to, reason=None):
            S.update_declaration_customs_status(frm, did)
            payload = {"customsStatus": to}
            if reason is not None:
                payload["rejectReason"] = reason
            r = h5.post(f"/m/customs/declaration/{did}/status", payload)
            return r, now()

        r, s = admin_flow(0, 1)
        assert r.code == 200 and s == 1, f"管理页 0→1 应允许: {r} DB={s}"
        r, s = admin_flow(1, 2)
        assert r.code == 200 and s == 2, f"管理页 1→2 应允许: {r} DB={s}"
        r, s = admin_flow(0, 2)
        assert r.code == 400 and s == 0, f"管理页 0→2 应拒绝: {r} DB={s}"
        r, s = admin_flow(2, 1)
        assert r.code == 400 and s == 2, f"管理页 2→1（放行终态）应拒绝: {r} DB={s}"

        r, s = admin_flow(0, 3)
        assert r.code == 200 and s == 3, f"管理页 0→3（报关受阻）应允许: {r} DB={s}"
        r, s = h5_flow(0, 3, "查验不合格，需补单证")
        assert r.code == 200 and s == 3, f"移动端 0→3（带驳回原因）应允许: {r} DB={s}"

        r, s = admin_flow(3, 0)
        assert r.code == 200 and s == 0, f"管理页 3→0（重新申报）应允许: {r} DB={s}"
        r, s = h5_flow(3, 0)
        assert r.code == 200 and s == 0, f"移动端 3→0 应允许: {r} DB={s}"

        r, s = h5_flow(2, 0)
        assert r.code == 400 and s == 2, f"移动端 2→0（放行终态）应拒绝: {r} DB={s}"
        r, s = h5_flow(0, 2)
        assert r.code == 400 and s == 0, f"移动端 0→2 跳变应拒绝: {r} DB={s}"
        r, s = h5_flow(0, 3, None)
        assert r.code == 400 and s == 0, f"移动端 0→3 无驳回原因应拒绝: {r} DB={s}"
    finally:
        cleanup_declaration_by_no(decl_no)
        cleanup_order(order_no)

def test_exception_state_machine_matrix():
    """异常处置：0→1、1→2 允许；2→0 回退拒绝；handleStatus=9 枚举拒绝"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no, remark = f"PWESM-{suffix}", f"PW状态机-异常-{suffix}"
    try:
        insert_pw_task(task_no, task_status=0, remark=remark)
        tid = Q.task_id_by_no(task_no)["id"]
        S.insert_unhandled_exception(tid, f'PW状态机-异常单-{suffix}')
        eid = Q.exception_id_by_task_id(tid)["id"]
        api = _admin()

        def flow(frm, to, with_result=True):
            S.update_exception_handle_status(frm, eid)
            payload = {"id": eid, "handleStatus": to}
            if to != 0 and with_result:
                payload["handleResult"] = "PW状态机-处置结论"
            r = api.put("/exception/update", payload)
            now = Q.exception_handle_status_by_id(eid)["s"]
            return r, now

        r, s = flow(0, 1)
        assert r.code == 200 and s == 1, f"0→1 应允许: {r} DB={s}"
        r, s = flow(1, 2)
        assert r.code == 200 and s == 2, f"1→2 应允许: {r} DB={s}"
        r, s = flow(2, 0, with_result=False)
        assert r.code == 400 and s == 2, f"2→0 回退应拒绝: {r} DB={s}"
        r, s = flow(0, 9)
        assert r.code == 400 and s == 0, f"handleStatus=9 应被枚举校验拒绝: {r} DB={s}"
    finally:
        cleanup_task_cascade(remark)
