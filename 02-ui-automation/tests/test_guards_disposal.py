"""D 类危险操作守卫 + E 类处置/回收站（对齐 probe_d_class_guard / probe_e_class_disposal / probe_class_rules 已执行结论）。"""
import uuid

from config import (LOGIN_PASSWORD, LOGIN_USERNAME, VIEWER_PASSWORD,
                    VIEWER_USERNAME)
from pages.api import ApiSession
"""D 类危险操作守卫 + E 类处置/回收站（对齐 probe_d_class_guard / probe_e_class_disposal / probe_class_rules 已执行结论）。"""

from utils import queries as Q
from utils.seed import (cleanup_role_by_code, cleanup_supplier_by_name,
                        cleanup_sys_user, cleanup_task_cascade, insert_pw_task)
from utils import seed as S

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def _uid(name):
    return uuid.uuid4().hex[:8].lower() + name

def test_user_guards_nonexistent_and_self_role_change():
    """删不存在用户/角色 400 业务语义；管理员不可修改自己角色（含造数管理员自降级）"""
    probe_username = _uid("pwadm")
    admin = _admin()
    try:
        r = admin.delete("/user/delete/99999999")
        assert r.code == 400 and "不存在或已被删除" in r.msg, \
            f"删不存在用户应 400 业务语义而非 500: {r}"
        r = admin.delete("/role/99999999")
        assert r.code == 400 and "不存在或已被删除" in r.msg, \
            f"删不存在角色应 400 业务语义（非假成功）: {r}"

        admin_id = Q.user_id_by_username(LOGIN_USERNAME)["id"]
        r = admin.put("/user/update", {"id": admin_id, "roleId": 3})
        assert r.code == 400 and "不能修改自己的角色" in r.msg, \
            f"管理员改自己角色应被拒: {r}"
        row = Q.user_role_id_status_by_id(admin_id)
        assert row["role_id"] == 1 and row["status"] == 1, f"admin 角色/状态被改动: {row}"

        r = admin.post("/user/add", {"username": probe_username, "password": "RuleAdmin@2026",
                                     "realName": "PW守卫管理员", "roleId": 1, "status": 1})
        assert r.code == 200, f"造数管理员创建失败: {r}"
        probe = ApiSession().login_backend(probe_username, "RuleAdmin@2026")
        probe_uid = Q.user_id_by_username(probe_username)["id"]
        r = probe.put("/user/update", {"id": probe_uid, "roleId": 3})
        assert r.code == 400 and "不能修改自己的角色" in r.msg, \
            f"管理员自我降级应被拒: {r}"
        assert Q.user_role_id_by_id(probe_uid)["role_id"] == 1, \
            "自我降级被拒后 DB 仍应保持 ADMIN"

        r = admin.delete(f"/user/delete/{probe_uid}")
        assert r.code == 200, f"删除非最后一个管理员应成功: {r}"
        assert Q.user_id_by_id(probe_uid) is None, \
            "删除后用户仍存在"
    finally:
        cleanup_sys_user(probe_username)

def test_role_duplicate_code_and_unused_delete():
    """角色编码唯一：重复拒绝（DB 只 1 条）；未被引用角色可正常删除"""
    suffix = uuid.uuid4().hex[:6].upper()
    code, name = f"PWROLE_{suffix}", f"PW守卫角色-{suffix}"
    admin = _admin()
    try:
        r = admin.post("/role/add", {"roleName": name, "roleCode": code,
                                     "remark": "PW守卫", "permissionIds": []})
        assert r.code == 200, f"新增角色失败: {r}"
        rid = Q.role_id_by_code(code)["id"]

        r2 = admin.post("/role/add", {"roleName": name + "2", "roleCode": code,
                                      "remark": "重复编码", "permissionIds": []})
        assert r2.code != 200 and "已存在" in r2.msg, f"角色编码重复应被拒: {r2}"
        assert Q.count_role_by_code(code)["c"] == 1, \
            "重复编码产生了第二条角色"

        r = admin.delete(f"/role/{rid}")
        assert r.code == 200, f"未引用角色应可删除: {r}"
        assert Q.role_id_by_id(rid) is None, "删除后角色仍存在"
    finally:
        cleanup_role_by_code(code)

def test_exception_disposal_requires_result_and_notifies_driver():
    """处置结果空/纯空格拒绝且状态不变；处置完成后闭环通知司机 +1"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no, remark = f"PWED-{suffix}", f"PW处置-{suffix}"
    try:
        insert_pw_task(task_no, task_status=1, driver_id=1, remark=remark)
        tid = Q.task_id_by_no(task_no)["id"]
        S.insert_unhandled_exception(tid, f'PW处置异常-{suffix}')
        eid = Q.exception_id_by_task_id(tid)["id"]
        api = _admin()

        r = api.put("/exception/update", {"id": eid, "handleStatus": 1})
        assert r.code == 400 and "不能为空" in r.msg, \
            f"进入处置不带处理结果应拒绝: {r}"
        r = api.put("/exception/update", {"id": eid, "handleStatus": 1, "handleResult": "   "})
        assert r.code == 400 and "不能为空" in r.msg, \
            f"纯空格处理结果应被 trim 判空拒绝: {r}"
        assert Q.exception_handle_status_by_id(eid)["s"] == 0, "被拒后异常状态不应变化"

        msg_before = Q.count_message_by_driver_id(1)["c"]
        r = api.put("/exception/update",
                    {"id": eid, "handleStatus": 2, "handleResult": "PW处置-已联系司机复测"})
        assert r.code == 200, f"带处理结果处置应成功: {r}"
        row = Q.exception_handle_result(eid)
        assert row["handle_status"] == 2 and "复测" in (row["handle_result"] or ""), \
            f"处置状态/结果未落库: {row}"
        msg_after = Q.count_message_by_driver_id(1)["c"]
        assert msg_after == msg_before + 1, \
            f"处置闭环应通知司机 +1: before={msg_before} after={msg_after}"
    finally:
        cleanup_task_cascade(remark)

def test_recycle_restore_idempotent_and_viewer_forbidden():
    """回收站：恢复后重复恢复明确拒绝（不误报成功）；只读角色恢复 403 且数据不动"""
    suffix = uuid.uuid4().hex[:6]
    name_a, name_b = f"PW回收-A-{suffix}", f"PW回收-B-{suffix}"
    admin = _admin()
    try:
        # ---- A：恢复幂等 ----
        r = admin.post("/supplier/add", {"supplierName": name_a, "contactPerson": "PW",
                                         "phone": "13800000001", "status": 1})
        assert r.code == 200, f"造数供应商 A 失败: {r}"
        sid = Q.supplier_id_by_name(name_a)["id"]
        assert admin.delete(f"/supplier/{sid}").code == 200
        assert Q.supplier_deleted_by_id(sid)["deleted"] == 1

        lst = admin.get("/recycle/list?type=supplier")
        assert lst.code == 200 and any(str(x.get("id")) == str(sid) for x in (lst.data or [])), \
            f"已删供应商应在回收站列表可见: {lst}"

        r = admin.post(f"/recycle/supplier/{sid}/restore")
        assert r.code == 200 and Q.supplier_deleted_by_id(sid)["deleted"] == 0, f"恢复应 deleted=0: {r}"
        r = admin.post(f"/recycle/supplier/{sid}/restore")
        assert r.code != 200 and "不存在或未被删除" in r.msg, \
            f"重复恢复应明确拒绝: {r}"
        assert Q.supplier_deleted_by_id(sid)["deleted"] == 0, \
            "重复恢复误改了 deleted"

        # ---- B：只读角色无权恢复 ----
        r = admin.post("/supplier/add", {"supplierName": name_b, "contactPerson": "PW",
                                         "phone": "13800000002", "status": 1})
        assert r.code == 200, f"造数供应商 B 失败: {r}"
        sid_b = Q.supplier_id_by_name(name_b)["id"]
        assert admin.delete(f"/supplier/{sid_b}").code == 200
        viewer = ApiSession().login_backend(VIEWER_USERNAME, VIEWER_PASSWORD)
        r = viewer.post(f"/recycle/supplier/{sid_b}/restore")
        assert r.code == 403, f"只读角色恢复应 403: {r}"
        assert Q.supplier_deleted_by_id(sid_b)["deleted"] == 1, \
            "只读角色恢复被拒后数据不应变化"
    finally:
        cleanup_supplier_by_name(name_a)
        cleanup_supplier_by_name(name_b)

def test_class_rules_uniqueness_blank_and_missing_delete():
    """同类规则一致性：重名拒绝、空串/纯空格字段拒绝且不落库、删不存在 id 返回业务 400"""
    suffix = uuid.uuid4().hex[:6].upper()
    sup_name = f"PW唯一供应商-{suffix}"
    admin = _admin()
    try:
        # 1) supplier 重名拒绝，DB 只有 1 条
        payload = {"supplierName": sup_name, "contactPerson": "PW", "phone": "13800000000",
                   "address": "PW地址", "businessScope": "PW范围", "status": 1}
        r = admin.post("/supplier/add", payload)
        assert r.code == 200, f"首次新增供应商失败: {r}"
        r2 = admin.post("/supplier/add", {**payload, "contactPerson": "重复"})
        assert r2.code != 200 and "已存在" in r2.msg, f"supplier 重名应被拒: {r2}"
        assert Q.count_supplier_by_name(sup_name)["c"] == 1, "supplier 重名落库了多条"

        # 2) 空串 / 纯空格：各实体必须拒绝且不产生新行
        blank_cases = [
            ("supplier", Q.count_blank_supplier_names,
             "/supplier/add", {"supplierName": "   ", "contactPerson": "x", "phone": "1",
                               "address": "x", "businessScope": "x", "status": 1}),
            ("warehouse", Q.count_blank_warehouse_names,
             "/warehouse/add", {"warehouseName": "", "address": "空名", "contactPerson": "x",
                                "phone": "1", "capacity": 1, "status": 1}),
            ("logistics_node", Q.count_blank_node_names,
             "/logisticsNode/add", {"nodeCode": "", "nodeName": "", "nodeType": "中转站",
                                    "address": "x", "contactPerson": "x", "phone": "1",
                                    "status": 1}),
            ("vehicle", Q.count_blank_vehicle_plates,
             "/vehicle/add", {"plateNo": "   ", "vehicleType": "冷藏车", "vehicleStatus": 0}),
            ("goods", Q.count_blank_goods_nos,
             "/goods/add", {"goodsNo": "   ", "goodsName": "   ", "goodsCategory": "x",
                            "unit": "箱", "price": 1, "supplierId": 1, "status": 1}),
        ]
        for label, cnt_fn, path, body in blank_cases:
            before = cnt_fn()["c"]
            r = admin.post(path, body)
            after = cnt_fn()["c"]
            assert r.code != 200 and after == before, \
                f"{label} 空白字段应被拒且不落库: code={r.code} msg={r.msg} before={before} after={after}"

        # 3) 删不存在 id：业务语义 400，不报 500
        for path, label in [("/supplier/99999999", "supplier"),
                            ("/warehouse/99999999", "warehouse"),
                            ("/logisticsNode/99999999", "logistics_node")]:
            r = admin.delete(path)
            assert r.code not in (200, 500), f"删不存在{label}应业务拒绝非 500: {r}"
            assert "不存在" in r.msg, f"删不存在{label}文案应说明不存在: {r.msg}"
    finally:
        cleanup_supplier_by_name(sup_name)
