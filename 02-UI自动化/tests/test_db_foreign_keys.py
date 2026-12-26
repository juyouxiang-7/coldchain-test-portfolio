"""DB 层物理外键兜底（对齐 probe_r3「无 Java 接口的 5 个外键」直插验证）：
应用层不校验的关联表，直接 SQL 插入不存在的父 id 必须被数据库外键拒绝。"""
import pymysql

from utils import queries as Q
from utils import seed as S


def test_db_foreign_keys_reject_missing_parent():
    rid = Q.first_route_id()["id"]
    nid = Q.first_node_id()["id"]
    role_id = Q.first_role_id()["id"]
    pid = Q.first_permission_id()["id"]

    probes = [
        ("transport_route_node.route_id", S.insert_probe_route_node, 999999, nid),
        ("transport_route_node.node_id", S.insert_probe_route_node, rid, 999999),
        ("sys_role_permission.role_id", S.insert_probe_role_permission, 999999, pid),
        ("sys_role_permission.permission_id", S.insert_probe_role_permission, role_id, 999999),
        ("sys_user_permission.user_id", S.insert_probe_user_permission, 999999, "pw:fk:probe"),
    ]
    try:
        for label, insert_fn, first, second in probes:
            raised = False
            try:
                insert_fn(first, second)
            except pymysql.err.IntegrityError:
                raised = True
            assert raised, f"{label} 缺物理外键：插入不存在父 id 未被 DB 拒绝"
    finally:
        # 兜底清掉任何意外落库的脏行
        S.delete_probe_route_nodes()
        S.delete_probe_role_permissions()
        S.delete_probe_user_permissions()

    assert Q.count_probe_route_nodes()["c"] == 0
    assert Q.count_probe_role_permissions()["c"] == 0
    assert Q.count_probe_user_permissions('pw:fk:probe')["c"] == 0
