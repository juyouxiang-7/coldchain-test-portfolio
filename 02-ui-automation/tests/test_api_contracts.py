"""接口契约：任务订单号存在性（REL-058）、异常描述校验（BUG-89）、分页参数归一化与深度上限（RQ-04）。"""
import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
"""接口契约：任务订单号存在性（REL-058）、异常描述校验（BUG-89）、分页参数归一化与深度上限（RQ-04）。"""

from utils import queries as Q
from utils.seed import (cleanup_order, cleanup_task_cascade, insert_pw_order,
                        insert_pw_task)
from utils import seed as S

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def _u(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"

def test_task_order_no_existence_validation():
    """REL-058：任务 add/update 传不存在订单号 400；不传订单号可建；正常订单号/改单通过"""
    a = _admin()
    tag = _u("PWREL")
    fake = _u("PWNO-NOTEXIST")
    route = Q.first_route_id()
    vehicle = Q.first_vehicle_id()
    driver = Q.first_driver_id()
    real_order = Q.latest_order_no()["order_no"]
    base = {"routeId": route["id"], "vehicleId": vehicle["id"], "driverId": driver["id"],
            "cargoType": tag, "requireTemp": 4,
            "planStartTime": "2026-12-05T08:00:00", "planEndTime": "2026-12-05T20:00:00",
            "taskStatus": 0, "remark": tag}
    try:
        # add 不存在订单号 → 400 + 文案含单号
        r = a.post("/task/add", {**base, "orderNo": fake})
        assert r.code == 400 and fake in r.msg, f"不存在订单号应 400: {r}"
        assert Q.count_task_by_remark(tag)["c"] == 0

        # add 不传订单号 → 200（存量无订单任务兼容）
        r = a.post("/task/add", base)
        assert r.code == 200, f"不传订单号应可建: {r}"
        # add 真实订单号 → 200
        r = a.post("/task/add", {**base, "orderNo": real_order})
        assert r.code == 200, f"真实订单号应可建: {r}"

        tasks = Q.task_refs_by_remark(tag)
        assert len(tasks) == 2, f"应创建 2 条任务: {tasks}"
        t_real = next((t for t in tasks if t["order_no"] == real_order), None)
        assert t_real, f"未找到带真实订单号的任务: {tasks}"

        # update 改成不存在订单号 → 400 + 文案含单号
        r = a.put("/task/update", {**base, "id": t_real["id"], "orderNo": fake})
        assert r.code == 400 and fake in r.msg, f"update 不存在订单号应 400: {r}"
        assert Q.task_order_no_by_id(t_real['id'])["order_no"] \
            == real_order, "被拒后订单号不应变化"

        # update 保留原订单号 → 200（改单不被误伤）
        r = a.put("/task/update", {**base, "id": t_real["id"], "orderNo": real_order})
        assert r.code == 200, f"保留原订单号 update 应通过: {r}"
    finally:
        # 本用例可能建出两条同 remark 任务，逐条清子表再删任务
        for t in Q.task_id_no_list_by_remark(tag):
            S.delete_notice_by_task_id(t['id'])
            S.delete_exception_by_task_id(t['id'])
            S.delete_message_by_task_id(t['id'])
            S.delete_temperature_by_task_id(t['task_no'])
            S.delete_trace_record_by_task_no(t['task_no'])
            S.delete_task_by_id(t['id'])

def test_exception_description_validation():
    """BUG-89：异常描述缺失/超 512 字均 400 且不落库；合法入参可建"""
    a = _admin()
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWEXC-{suffix}"
    remark = f"PW异常校验-{suffix}"
    tag = remark
    try:
        insert_pw_task(task_no, task_status=0, remark=remark)
        tid = Q.task_id_by_no(task_no)["id"]
        r = a.post("/exception/add", {"taskId": tid, "exceptionType": "温度异常"})
        assert r.code == 400 and "异常描述" in r.msg, f"缺异常描述应 400: {r}"
        r = a.post("/exception/add", {"taskId": tid, "exceptionType": "温度异常",
                                      "exceptionDesc": "超" * 600})
        assert r.code == 400, f"超长描述应 400: {r}"
        r = a.post("/exception/add", {"taskId": tid, "exceptionType": "温度异常",
                                      "exceptionDesc": "PW校验-合法描述"})
        assert r.code == 200, f"合法异常应可新增: {r}"
        row = Q.latest_exception_full(tid)
        assert row and row["exception_desc"] == "PW校验-合法描述" and row["handle_status"] == 0, \
            f"异常单字段不符: {row}"
    finally:
        cleanup_task_cascade(tag)

def test_purchase_paging_normalization_and_depth_limits():
    """RQ-04：size/page 归一化、size>200 钳制、非数值 400、页深上限 page*size<=10000"""
    a = _admin()
    r = a.get("/purchase/page")
    assert r.code == 200, f"默认分页失败: {r}"
    d = r.data
    for k in ("total", "page", "size", "pages", "maxPage", "list"):
        assert k in d, f"分页返回缺键 {k}: {d.keys()}"
    assert d["page"] == 1 and d["size"] == 20, f"默认 page/size 不符: {d['page']}/{d['size']}"
    assert len(d["list"]) == min(20, d["total"]), "默认每页条数不符"

    r = a.get("/purchase/page", params={"size": 0})
    assert r.code == 200 and r.data["size"] == 20 and len(r.data["list"]) <= 20, \
        f"size<1 应归一为 20: {r}"
    r = a.get("/purchase/page", params={"page": 0, "size": 5})
    assert r.code == 200 and r.data["page"] == 1, f"page<1 应归一为 1: {r}"
    r = a.get("/purchase/page", params={"size": 201})
    assert r.code == 200 and r.data["size"] == 200 and len(r.data["list"]) <= 200, \
        f"size>200 应钳到 200: {r}"
    r = a.get("/purchase/page", params={"size": "abc"})
    assert r.code == 400, f"非数值 size 应 400: {r}"

    # 页深上限：page*size <= 10000（size=20 → 500 页；size=200 → 50 页）
    r = a.get("/purchase/page", params={"page": 500, "size": 20})
    assert r.code == 200 and r.data["page"] == 500 and r.data["maxPage"] == 500, \
        f"边界页 500 应允许: {r}"
    r = a.get("/purchase/page", params={"page": 501, "size": 20})
    assert r.code == 400 and any(k in r.msg for k in ("500", "10000", "筛查")), \
        f"超限 page=501 应 400: {r}"
    r = a.get("/purchase/page", params={"page": 50, "size": 200})
    assert r.code == 200 and r.data["maxPage"] == 50, f"size=200 边界 50 页应允许: {r}"
    r = a.get("/purchase/page", params={"page": 51, "size": 200})
    assert r.code == 400 and "50" in r.msg, f"size=200 超限 page=51 应 400: {r}"
    r = a.get("/purchase/page", params={"page": 1, "size": 99999})
    assert r.code == 200 and r.data["size"] == 200 and r.data["maxPage"] == 50, \
        f"应先归一 size 再判上限: {r}"
    r = a.get("/purchase/page", params={"page": 2147483647, "size": 20})
    assert r.code in (400, 200) and r.code != 500, f"极大 page 不应 500/溢出: {r}"
    assert r.code == 400, f"极大 page 应被 400 拒绝: {r}"

def test_customs_declaration_order_validation():
    """BUG-98 回归：报关单 add/update 不允许挂不存在订单号（400 且不落库）；缺 orderNo 400；非 0 初始状态 400"""
    a = _admin()
    order_no = _u("PWCUSV-O")
    fake = _u("PWCUSV-NOEXIST")
    decl_created = None
    try:
        # 缺 orderNo → 400 文案点名 orderNo
        r = a.post("/customs/add", {"cargoName": "PW报关校验", "customsStatus": 0})
        assert r.code == 400 and "orderNo" in r.msg, f"缺 orderNo 应 400: {r}"

        # 不存在订单号 → 400「关联订单不存在」且不落库
        r = a.post("/customs/add", {"orderNo": fake, "cargoName": "PW报关校验",
                                    "customsStatus": 0})
        assert r.code == 400 and "关联订单不存在" in r.msg, f"不存在订单应 400: {r}"
        assert Q.count_declaration_by_order_no(fake)["c"] == 0, "非法订单号报关单不应落库"

        # 合法订单：非 0 初始状态 → 400「只能为 0」且不落库
        insert_pw_order(order_no, order_status=1, payment_status=1, remark="PW报关校验单")
        r = a.post("/customs/add", {"orderNo": order_no, "cargoName": "PW报关校验",
                                    "customsStatus": 1})
        assert r.code == 400 and "只能为 0" in r.msg, f"新增非 0 状态应 400: {r}"
        assert Q.count_declaration_by_order_no(order_no)["c"] == 0

        # 合法订单 + 状态 0 → 200 落库
        r = a.post("/customs/add", {"orderNo": order_no, "cargoName": "PW报关校验",
                                    "customsStatus": 0})
        assert r.code == 200, f"合法报关单新增失败: {r}"
        decl_created = Q.declaration_state_by_order_no(order_no)
        assert decl_created and decl_created["s"] == 0, f"报关单未按要求落库: {decl_created}"

        # update 改挂不存在订单号 → 400 且原订单号不变
        r = a.put("/customs/update", {"id": decl_created["id"], "orderNo": fake})
        assert r.code == 400 and "关联订单不存在" in r.msg, f"update 挂不存在订单应 400: {r}"
        assert Q.declaration_order_no_by_id(decl_created['id'])["o"] == order_no, "被拒后报关单订单号不应被改写"
    finally:
        S.delete_declaration_by_order_no(order_no)
        cleanup_order(order_no)
