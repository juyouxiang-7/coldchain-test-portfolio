import uuid
from datetime import datetime

import requests

from config import BASE_URL
from utils.db import ex, q, q1

PAGING_PREFIX = "PWSEED-PG-"


def register_customer():
    username = "pwsmk" + uuid.uuid4().hex[:10]
    password = "pwsmoke123"
    r = requests.post(f"{BASE_URL}/c/register",
                      json={"username": username, "password": password, "nickname": "PW冒烟"},
                      timeout=10)
    assert r.status_code == 200 and r.json().get("code") == 200, \
        f"客户注册失败: {r.status_code} {r.text[:200]}"
    return username, password


def cleanup_customer(username):
    ex("delete from trace_record where task_no in (select task_no from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from temperature where task_id in (select task_no from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from transport_exception where task_id in (select id from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from transport_notice where task_id in (select id from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from driver_message where task_id in (select id from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from transport_task where order_no in (select order_no from purchase_order "
       "where customer_id=(select id from customer where username=%s))", (username,))
    ex("delete from purchase_order_item where order_no in (select order_no from purchase_order "
       "where customer_id=(select id from customer where username=%s))", (username,))
    ex("delete from purchase_order where customer_id=(select id from customer where username=%s)",
       (username,))
    ex("delete from customer where username=%s", (username,))


def restore_goods_stock(goods_id, qty):
    ex("update goods set stock = stock + %s where id=%s", (int(qty), goods_id))


def cleanup_order(order_no):
    if not order_no:
        return
    ex("delete from purchase_order_item where order_no=%s", (order_no,))
    ex("delete from purchase_order where order_no=%s", (order_no,))


def cleanup_customs(order_no):
    if not order_no:
        return
    ex("delete from customs_declaration where order_no=%s", (order_no,))


def cleanup_task_by_remark(remark):
    row = q1("select id from transport_task where remark=%s", (remark,))
    if row:
        ex("delete from transport_task where id=%s", (row["id"],))


def cleanup_paging_rows():
    ex("delete from purchase_order_item where order_no like %s", (PAGING_PREFIX + "%",))
    ex("delete from purchase_order where order_no like %s", (PAGING_PREFIX + "%",))


def seed_paging_rows(need=21):
    cleanup_paging_rows()
    have = q1("select count(*) c from purchase_order")["c"]
    add = max(0, need - have)
    if not add:
        return
    combo = q1("select (select id from supplier order by id limit 1) sid, "
               "(select id from warehouse order by id limit 1) wid")
    assert combo and combo["sid"] and combo["wid"], "缺少供应商或仓库种子数据"
    for i in range(add):
        ex("insert into purchase_order (order_no, supplier_id, warehouse_id, total_amount, "
           "currency, order_status, order_time, remark, create_time, update_time) "
           "values (%s, %s, %s, 0, 'CNY', 0, now(), %s, now(), now())",
           (f"{PAGING_PREFIX}{i + 1:03d}", combo["sid"], combo["wid"], "PW分页前置数据"))


def cleanup_task_cascade(remark):
    """按备注清理自建任务及其温控/异常/通知副产物（先子表后任务）"""
    row = q1("select id, task_no from transport_task where remark=%s", (remark,))
    if not row:
        return
    tid, task_no = row["id"], row["task_no"]
    ex("delete from transport_notice where task_id=%s", (tid,))
    ex("delete from transport_exception where task_id=%s", (tid,))
    ex("delete from temperature where task_id=%s", (task_no,))
    ex("delete from driver_message where task_id=%s", (tid,))
    ex("delete from trace_record where task_no=%s", (task_no,))
    ex("delete from transport_task where id=%s", (tid,))


def cleanup_goods_by_no(goods_no):
    if not goods_no:
        return
    ex("delete from goods where goods_no=%s", (goods_no,))


def cleanup_supplier_by_name(name):
    if not name:
        return
    ex("delete from supplier where supplier_name=%s", (name,))


def insert_pw_order(order_no, supplier_id=1, warehouse_id=1, order_status=1,
                    payment_status=0, total_amount=18.0, remark="PW冒烟",
                    customer_id=None):
    """直接造一条采购订单（供应商接单/拒单、H5 通关等待测业务的前置数据）"""
    ex("insert into purchase_order (order_no, supplier_id, warehouse_id, total_amount, currency, "
       "order_status, order_time, remark, customer_id, payment_status, create_time, update_time) "
       "values (%s, %s, %s, %s, 'CNY', %s, now(), %s, %s, %s, now(), now())",
       (order_no, supplier_id, warehouse_id, total_amount, order_status, remark,
        customer_id, payment_status))


def insert_pw_declaration(order_no, declaration_no, customs_status=0,
                          cargo_name="PW冒烟-榴莲", origin="泰国", port="磨憨口岸", value=88.0):
    """直接造一条报关单（H5 通关推进/驳回/重新发起的前置数据）"""
    ex("insert into customs_declaration (order_no, declaration_no, cargo_name, origin, weight, "
       "value, port, customs_status, declare_time, remark, reject_reason, create_time, update_time) "
       "values (%s, %s, %s, %s, 10, %s, %s, %s, now(), %s, '', now(), now())",
       (order_no, declaration_no, cargo_name, origin, value, port, customs_status, "PW冒烟"))


def cleanup_declaration_by_no(declaration_no):
    if not declaration_no:
        return
    ex("delete from customs_declaration where declaration_no=%s", (declaration_no,))


def cleanup_order_chain(order_no, restore_stock=True):
    """清理 C 端订单整链：任务子表→任务→报关单→归还库存→明细→订单，并复位车辆状态"""
    if not order_no:
        return
    tasks = q1("select count(*) c from transport_task where order_no=%s", (order_no,))["c"]
    rows = []
    if tasks:
        rows = q("select id, task_no, vehicle_id, customs_vehicle_id from transport_task "
                 "where order_no=%s", (order_no,))
        for t in rows:
            ex("delete from transport_notice where task_id=%s", (t["id"],))
            ex("delete from transport_exception where task_id=%s", (t["id"],))
            ex("delete from temperature where task_id=%s", (t["task_no"],))
            ex("delete from driver_message where task_id=%s", (t["id"],))
            ex("delete from trace_record where task_no=%s", (t["task_no"],))
        ex("delete from transport_task where order_no=%s", (order_no,))
        for vid in sorted({v for t in rows for v in (t["vehicle_id"], t["customs_vehicle_id"]) if v}):
            # 只复位非在役车辆：夹具里 1/2 号车本身就是占用态（status=1），别误伤
            ex("update vehicle set vehicle_status=0 where id=%s and vehicle_status not in (0, 1)", (vid,))
    ex("delete from customs_declaration where order_no=%s", (order_no,))
    if restore_stock:
        for it in q("select goods_id, goods_num from purchase_order_item where order_no=%s",
                    (order_no,)):
            qty = int(it["goods_num"])
            if qty > 0:
                ex("update goods set stock = stock + %s where id=%s", (qty, it["goods_id"]))
    cleanup_order(order_no)


# ---------- 基础资料页（仓库/节点/路线/车辆/司机/用户/角色/审计/通知/任务）造数与清理 ----------

def cleanup_warehouse_by_name(name):
    if name:
        ex("delete from warehouse where warehouse_name=%s", (name,))


def cleanup_node_by_code(code):
    if not code:
        return
    row = q1("select id from logistics_node where node_code=%s", (code,))
    if row:
        ex("delete from transport_route_node where node_id=%s", (row["id"],))
        ex("delete from logistics_node where id=%s", (row["id"],))


def cleanup_route_by_name(name):
    if not name:
        return
    row = q1("select id from transport_route where route_name=%s", (name,))
    if row:
        ex("delete from transport_route_node where route_id=%s", (row["id"],))
        ex("delete from transport_route where id=%s", (row["id"],))


def reset_driver_vehicle(driver_id):
    if driver_id:
        ex("update driver set vehicle_plate=null where id=%s", (driver_id,))


def cleanup_vehicle_by_plate(plate):
    if not plate:
        return
    v = q1("select id from vehicle where plate_no=%s", (plate,))
    if v:
        ex("update driver set vehicle_plate=null where vehicle_plate=%s", (plate,))
        ex("delete from vehicle where id=%s", (v["id"],))


def cleanup_driver_by_license(license_no):
    if not license_no:
        return
    d = q1("select id, vehicle_plate from driver where license_no=%s", (license_no,))
    if d:
        if d["vehicle_plate"]:
            ex("update vehicle set driver_id=null where plate_no=%s", (d["vehicle_plate"],))
        ex("delete from driver where id=%s", (d["id"],))


def cleanup_sys_user(username):
    if not username:
        return
    row = q1("select id from sys_user where username=%s", (username,))
    if row:
        ex("delete from sys_user_permission where user_id=%s", (row["id"],))
        ex("delete from sys_user where id=%s", (row["id"],))


def cleanup_role_by_code(role_code):
    if not role_code:
        return
    r = q1("select id from sys_role where role_code=%s", (role_code,))
    if r:
        ex("delete from sys_role_permission where role_id=%s", (r["id"],))
        ex("delete from sys_role where id=%s", (r["id"],))


def cleanup_audit_by_operator(operator):
    if operator:
        ex("delete from sys_audit_log where operator=%s", (operator,))


def insert_pw_audit_rows(operator, n=25, endpoint="/pw/probe"):
    for _ in range(n):
        ex("insert into sys_audit_log (operator, endpoint, http_method, params_digest, "
           "result_code, create_time) values (%s, %s, 'POST', '{}', 200, now())",
           (operator, endpoint))


def insert_pw_audit_at(operator, endpoint, create_time):
    ex("insert into sys_audit_log (operator, endpoint, http_method, params_digest, "
       "result_code, create_time) values (%s, %s, 'POST', '{}', 200, %s)",
       (operator, endpoint, create_time))


def insert_pw_notice(exception_id, title, content, is_read=0, task_id=None):
    ex("insert into transport_notice (exception_id, task_id, title, content, is_read, create_time) "
       "values (%s, %s, %s, %s, %s, now())",
       (exception_id, task_id, title, content, int(is_read)))


def cleanup_notice_by_title(title):
    if title:
        ex("delete from transport_notice where title=%s", (title,))


def insert_pw_task(task_no, cargo_type="PW冒烟货", task_status=0, remark="PW冒烟任务",
                   route_id=1, vehicle_id=3, driver_id=1, require_temp=4.0, order_no=None):
    ex("insert into transport_task (task_no, route_id, vehicle_id, driver_id, order_no, cargo_type, "
       "require_temp, plan_start_time, plan_end_time, task_status, remark, actual_start_time) "
       "values (%s, %s, %s, %s, %s, %s, %s, now(), date_add(now(), interval 4 hour), %s, %s, %s)",
       (task_no, route_id, vehicle_id, driver_id, order_no, cargo_type, require_temp,
        task_status, remark, datetime.now() if task_status == 1 else None))


def insert_pw_temperature(task_no, location, temp, status=1, remark="PW温控",
                          minutes_ago=60, plate="PW-TEMP-01", min_temp=2.0, max_temp=6.0,
                          humidity=85):
    ex("insert into temperature (task_id, vehicle_plate, current_temp, current_humidity, "
       "min_temp, max_temp, status, record_time, location, remark) "
       "values (%s, %s, %s, %s, %s, %s, %s, date_sub(now(), interval %s minute), %s, %s)",
       (task_no, plate, temp, humidity, min_temp, max_temp, int(status), int(minutes_ago),
        location, remark))


def cleanup_temperature_by_task(task_no):
    if task_no:
        ex("delete from temperature where task_id=%s", (task_no,))


def reset_driver_account(driver_id):
    ex("update driver set username=null, password=null, account_status=0 where id=%s", (driver_id,))


def insert_pw_driver_message(driver_id, task_id, title, content="", is_read=0):
    """直接造一条司机端消息（消息中心已读/未读态验证用）"""
    ex("insert into driver_message (driver_id, task_id, title, content, is_read, create_time) "
       "values (%s, %s, %s, %s, %s, now())",
       (driver_id, task_id, title, content, int(is_read)))
    return q1("select max(id) id from driver_message where driver_id=%s", (driver_id,))["id"]


def cleanup_binding_logs(driver_id=None, vehicle_plate=None):
    if driver_id:
        ex("delete from driver_vehicle_log where driver_id=%s", (driver_id,))
    if vehicle_plate:
        ex("delete from driver_vehicle_log where vehicle_plate=%s", (vehicle_plate,))


# ---------- 测试数据写入/清理（原 tests 内联 SQL 下沉） ----------
def assign_task_to_driver_username(username, task_id):
    return ex('update transport_task set driver_id=(select id from driver where username=%s) where id=%s', (username, task_id))

def backdate_order_time(order_id, minutes=20):
    return ex("update purchase_order set order_time = date_sub(now(), interval %s minute) where id=%s", (minutes, order_id))

def delete_declaration_by_order_no(order_no):
    return ex('delete from customs_declaration where order_no=%s', (order_no,))

def delete_driver_by_id(driver_id):
    return ex('delete from driver where id=%s', (driver_id,))

def delete_driver_by_license_no(license_no):
    return ex('delete from driver where license_no=%s', (license_no,))

def delete_exception_by_task_id(task_id):
    return ex('delete from transport_exception where task_id=%s', (task_id,))

def delete_exceptions_by_desc_like(exception_desc):
    return ex('delete from transport_exception where exception_desc like %s', (exception_desc,))

def delete_goods_by_no_like(goods_no):
    return ex('delete from goods where goods_no like %s', (goods_no,))

def delete_message_by_id(message_id):
    return ex('delete from driver_message where id=%s', (message_id,))

def delete_message_by_task_id(task_id):
    return ex('delete from driver_message where task_id=%s', (task_id,))

def delete_node_by_code(node_code):
    return ex('delete from logistics_node where node_code=%s', (node_code,))

def delete_notice_by_task_id(task_id):
    return ex('delete from transport_notice where task_id=%s', (task_id,))

def delete_order_item_by_order_no(order_no):
    return ex('delete from purchase_order_item where order_no=%s', (order_no,))

def delete_orders_by_no_like(order_no):
    return ex('delete from purchase_order where order_no like %s', (order_no,))

def delete_probe_role_permissions():
    return ex('delete from sys_role_permission where role_id=999999 or permission_id=999999')

def delete_probe_route_nodes():
    return ex('delete from transport_route_node where route_id=999999 or node_id=999999')

def delete_probe_user_permissions():
    return ex("delete from sys_user_permission where user_id=999999 or permission_code='pw:fk:probe'")

def delete_route_by_name(route_name):
    return ex('delete from transport_route where route_name=%s', (route_name,))

def delete_route_node_by_node_id(node_id):
    return ex('delete from transport_route_node where node_id=%s', (node_id,))

def delete_routes_by_name_like(route_name):
    return ex('delete from transport_route where route_name like %s', (route_name,))

def delete_supplier_by_name(supplier_name):
    return ex('delete from supplier where supplier_name=%s', (supplier_name,))

def delete_task_by_id(task_id):
    return ex('delete from transport_task where id=%s', (task_id,))

def delete_tasks_by_remark_like(remark):
    return ex('delete from transport_task where remark like %s', (remark,))

def delete_temperature_by_task_id(task_id):
    return ex('delete from temperature where task_id=%s', (task_id,))

def delete_trace_record_by_task_no(task_no):
    return ex('delete from trace_record where task_no=%s', (task_no,))

def delete_user_add_audit_logs(params_digest):
    return ex("delete from sys_audit_log where endpoint='/user/add' and params_digest like %s", (params_digest,))

def delete_user_by_username(username):
    return ex('delete from sys_user where username=%s', (username,))

def delete_users_by_username_like(username):
    return ex('delete from sys_user where username like %s', (username,))

def delete_vehicle_by_id(vehicle_id):
    return ex('delete from vehicle where id=%s', (vehicle_id,))

def delete_vehicles_by_plate_like(plate_no):
    return ex('delete from vehicle where plate_no like %s', (plate_no,))

def delete_warehouse_by_name(warehouse_name):
    return ex('delete from warehouse where warehouse_name=%s', (warehouse_name,))

def insert_empty_detail_order(order_no, customer_id):
    return ex("insert into purchase_order (order_no, supplier_id, warehouse_id, total_amount, currency, order_status, order_time, remark, customer_id, payment_status, create_time, update_time) values (%s, 1, 1, 0, 'CNY', 0, now(), 'PW空明细', %s, 0, now(), now())", (order_no, customer_id))

def insert_probe_goods_deleted(goods_no, goods_name, supplier_id):
    return ex("insert into goods (goods_no, goods_name, goods_category, supplier_id, standard_temp, shelf_life, unit, price, stock, status, create_time, deleted) values (%s, %s, '水果', %s, 4, 7, '箱', 10.5, 20, 1, now(), 1)", (goods_no, goods_name, supplier_id))

def insert_probe_goods_stock3(goods_no, goods_name):
    return ex("insert into goods (goods_no, goods_name, goods_category, supplier_id, standard_temp, price, stock, status, unit) values (%s, %s, '水果', 1, 4.0, 10.0, 3, 1, '件')", (goods_no, goods_name))

def insert_probe_role_permission(role_id, permission_id):
    return ex('insert into sys_role_permission(role_id, permission_id) values (%s, %s)', (role_id, permission_id))

def insert_probe_route_node(route_id, node_id):
    return ex('insert into transport_route_node(route_id, node_id) values (%s, %s)', (route_id, node_id))

def insert_probe_task_idempotent(task_no, order_no):
    return ex("insert into transport_task (task_no, route_id, vehicle_id, driver_id, order_no, cargo_type, require_temp, plan_start_time, plan_end_time, task_status) values (%s, 1, 1, 1, %s, 'PW幂等', 4, now(), now(), 2)", (task_no, order_no))

def insert_probe_task_smoke(task_no, order_no):
    return ex("insert into transport_task (task_no, route_id, vehicle_id, driver_id, order_no, cargo_type, require_temp, plan_start_time, plan_end_time, task_status) values (%s, 1, 1, 1, %s, 'PW冒烟', 4, now(), now(), 2)", (task_no, order_no))

def insert_probe_user_permission(user_id, permission_code):
    return ex('insert into sys_user_permission(user_id, permission_code) values (%s, %s)', (user_id, permission_code))

def insert_probe_vehicle(plate_no):
    return ex("insert into vehicle (plate_no, vehicle_type, max_load, temp_min, temp_max, vehicle_status) values (%s, '冷藏车', 6, -18, 4, 0)", (plate_no,))

def insert_route_node(route_id, node_id):
    return ex('insert into transport_route_node (route_id, node_id, node_order) values (%s, %s, 1)', (route_id, node_id))

def insert_unhandled_exception(task_id, exception_desc):
    return ex("insert into transport_exception (task_id, exception_type, exception_desc, handle_status, exception_time, create_time, update_time) values (%s, '温度异常', %s, 0, now(), now(), now())", (task_id, exception_desc))

def update_declaration_customs_status(customs_status, declaration_id):
    return ex('update customs_declaration set customs_status=%s where id=%s', (customs_status, declaration_id))

def update_exception_handle_status(handle_status, exception_id):
    return ex('update transport_exception set handle_status=%s where id=%s', (handle_status, exception_id))

def update_message_read_flag(is_read, message_id):
    return ex('update driver_message set is_read=%s where id=%s', (is_read, message_id))

def update_order_payment_status(payment_status, order_id):
    return ex('update purchase_order set payment_status=%s where id=%s', (payment_status, order_id))

def update_order_status(order_status, order_id):
    return ex('update purchase_order set order_status=%s where id=%s', (order_status, order_id))

def update_task_driver_id(driver_id, task_id):
    return ex('update transport_task set driver_id=%s where id=%s', (driver_id, task_id))

def update_task_driver_id_by_no(driver_id, task_no):
    return ex('update transport_task set driver_id=%s where task_no=%s', (driver_id, task_no))

def update_task_status(task_status, task_id):
    return ex('update transport_task set task_status=%s where id=%s', (task_status, task_id))

def update_task_status_by_no(task_status, task_no):
    return ex('update transport_task set task_status=%s where task_no=%s', (task_status, task_no))

def update_vehicle_status(vehicle_status, vehicle_id):
    return ex('update vehicle set vehicle_status=%s where id=%s', (vehicle_status, vehicle_id))
