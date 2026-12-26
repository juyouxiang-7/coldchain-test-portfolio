"""数据访问层（只读查询）：tests 不直接写 SQL，按领域语义调用本模块函数。

参数顺序与 SQL 占位符顺序一致；返回结构与底层 q/q1 一致（字典别名保持不变）。
写操作（造数/清理/状态回拨）见 utils/seed.py 末尾对应函数。"""
from utils.db import q, q1, wait_for

def any_free_active_driver():
    return q1("select id, driver_name from driver where status='active' and (vehicle_plate is null or vehicle_plate='') order by id limit 1")

def any_route_node():
    return q1('select n.id, n.node_name from logistics_node n join transport_route_node rn on rn.node_id=n.id limit 1')

def binding_actions_by_driver(driver_id):
    return q('select action, vehicle_plate from driver_vehicle_log where driver_id=%s order by id', (driver_id,))

def binding_actions_by_plate(vehicle_plate):
    return q('select action from driver_vehicle_log where vehicle_plate=%s order by id', (vehicle_plate,))

def count_active_goods():
    return q1('select count(*) c from goods where deleted=0')

def count_active_tasks():
    return q1('select count(*) c from transport_task where deleted=0 and task_status in (0,1)')

def count_audit_logs():
    return q1('select count(*) c from sys_audit_log')

def count_auth_audit_logs():
    return q1("select count(*) c from sys_audit_log where instr(endpoint,'login')>0 or instr(endpoint,'logout')>0")

def count_blank_goods_nos():
    return q1("select count(*) c from goods where trim(goods_no)=''")

def count_blank_node_names():
    return q1("select count(*) c from logistics_node where trim(node_name)='' or trim(node_code)=''")

def count_blank_supplier_names():
    return q1("select count(*) c from supplier where trim(supplier_name)=''")

def count_blank_vehicle_plates():
    return q1("select count(*) c from vehicle where trim(plate_no)=''")

def count_blank_warehouse_names():
    return q1("select count(*) c from warehouse where trim(warehouse_name)=''")

def count_declaration_by_order_no(order_no):
    return q1('select count(*) c from customs_declaration where order_no=%s', (order_no,))

def count_driver_by_license_no(license_no):
    return q1('select count(*) c from driver where license_no=%s', (license_no,))

def count_exception_by_task_id(task_id):
    return q1('select count(*) c from transport_exception where task_id=%s', (task_id,))

def count_exceptions_by_desc(exception_desc):
    return q1('select count(*) c from transport_exception where exception_desc=%s', (exception_desc,))

def count_exceptions_by_tasks(task_id_1, task_id_2):
    return q1('select count(*) c from transport_exception where task_id in (%s, %s)', (task_id_1, task_id_2))

def count_goods_by_no(goods_no):
    return q1('select count(*) c from goods where goods_no=%s', (goods_no,))

def count_goods_by_no_supplier_id(goods_no, supplier_id):
    return q1('select count(*) c from goods where goods_no=%s and supplier_id=%s', (goods_no, supplier_id))

def count_message_by_driver_id(driver_id):
    return q1('select count(*) c from driver_message where driver_id=%s', (driver_id,))

def count_node_by_id(node_id):
    return q1('select count(*) c from logistics_node where id=%s', (node_id,))

def count_node_by_name(node_name):
    return q1('select count(*) c from logistics_node where node_name=%s', (node_name,))

def count_node_by_code(node_code):
    return q1("select count(*) c from logistics_node where node_code=%s", (node_code,))

def count_order_by_supplier_id(supplier_id):
    return q1('select count(*) c from purchase_order where supplier_id=%s', (supplier_id,))

def count_order_item_by_goods_id(goods_id):
    return q1('select count(*) c from purchase_order_item where goods_id=%s', (goods_id,))

def count_order_item_by_order_no(order_no):
    return q1('select count(*) c from purchase_order_item where order_no=%s', (order_no,))

def count_order_items_missing_goods(order_no):
    return q1('select count(*) c from purchase_order_item where order_no=%s and goods_id=999999', (order_no,))

def count_orders():
    return q1('select count(*) c from purchase_order')

def count_orders_by_customer_username(username):
    return q1('select count(*) c from purchase_order o join customer c on c.id=o.customer_id where c.username=%s', (username,))

def count_orders_by_no(order_no):
    return q1('select count(*) c from purchase_order where order_no=%s', (order_no,))

def count_orders_on_day(order_time):
    return q1('select count(*) c from purchase_order where date(order_time)=%s', (order_time,))

def count_probe_role_permissions():
    return q1('select count(*) c from sys_role_permission where role_id=999999 or permission_id=999999')

def count_probe_route_nodes():
    return q1('select count(*) c from transport_route_node where route_id=999999 or node_id=999999')

def count_probe_user_permissions(permission_code):
    return q1('select count(*) c from sys_user_permission where user_id=999999 or permission_code=%s', (permission_code,))

def count_role_by_code(role_code):
    return q1('select count(*) c from sys_role where role_code=%s', (role_code,))

def count_role_perm_by_role_id(role_id):
    return q1('select count(*) c from sys_role_permission where role_id=%s', (role_id,))

def count_route_by_id(route_id):
    return q1('select count(*) c from transport_route where id=%s', (route_id,))

def count_route_by_name(route_name):
    return q1('select count(*) c from transport_route where route_name=%s', (route_name,))

def count_supplier_by_name(supplier_name):
    return q1('select count(*) c from supplier where supplier_name=%s', (supplier_name,))

def count_task_by_cargo_type(cargo_type):
    return q1('select count(*) c from transport_task where cargo_type=%s', (cargo_type,))

def count_task_by_remark(remark):
    return q1('select count(*) c from transport_task where remark=%s', (remark,))

def count_tasks_not_deleted():
    return q1('select count(*) c from transport_task where deleted=0')

def count_temperature_by_task_id(task_id):
    return q1('select count(*) c from temperature where task_id=%s', (task_id,))

def count_today_temperatures(task_id):
    return q1('select count(*) c from temperature where task_id=%s and record_time >= CURDATE()', (task_id,))

def count_transporting_tasks():
    return q1('select count(*) c from transport_task where deleted=0 and task_status=1')

def count_unread_messages(driver_id):
    return q1('select count(*) c from driver_message where driver_id=%s and is_read=0', (driver_id,))

def count_user_by_username(username):
    return q1('select count(*) c from sys_user where username=%s', (username,))

def count_users():
    return q1('select count(*) c from sys_user')

def count_vehicle_by_plate_no(plate_no):
    return q1('select count(*) c from vehicle where plate_no=%s', (plate_no,))

def count_warehouse_by_id(warehouse_id):
    return q1('select count(*) c from warehouse where id=%s', (warehouse_id,))

def count_warehouse_by_name(warehouse_name):
    return q1('select count(*) c from warehouse where warehouse_name=%s', (warehouse_name,))

def customer_id_by_username(username):
    return q1('select id from customer where username=%s', (username,))

def declaration_customs_status_by_id(declaration_id):
    return q1('select customs_status s from customs_declaration where id=%s', (declaration_id,))

def declaration_customs_status_by_no(declaration_no):
    return q1('select customs_status s from customs_declaration where declaration_no=%s', (declaration_no,))

def declaration_customs_status_reject_reason_by_no(declaration_no):
    return q1('select customs_status s, reject_reason r from customs_declaration where declaration_no=%s', (declaration_no,))

def declaration_id_by_no(declaration_no):
    return q1('select id from customs_declaration where declaration_no=%s', (declaration_no,))

def declaration_id_by_order_no(order_no):
    return q1('select id from customs_declaration where order_no=%s', (order_no,))

def declaration_no_customs_status_by_order_no(order_no):
    return q1('select declaration_no, customs_status cs from customs_declaration where order_no=%s', (order_no,))

def declaration_order_no_by_id(declaration_id):
    return q1('select order_no o from customs_declaration where id=%s', (declaration_id,))

def declaration_state_by_order_no(order_no):
    return q1('select id, customs_status s from customs_declaration where order_no=%s', (order_no,))

def declarations_by_order_no(order_no):
    return q1('select id, declaration_no, customs_status from customs_declaration where order_no=%s', (order_no,))

def dispatcher_role():
    return q1("select id, role_name from sys_role where role_code='DISPATCHER'")

def driver1_username():
    return q1('select username from driver where id=1')

def driver2_username():
    return q1('select username from driver where id=2')

def driver_account(driver_id):
    return q1('select username, password, account_status from driver where id=%s', (driver_id,))

def driver_by_license_no(license_no):
    return q1('select id, driver_name, phone, license_no, license_type, nationality, age, driving_years, status from driver where license_no=%s', (license_no,))

def driver_id_by_id(driver_id):
    return q1('select id from driver where id=%s', (driver_id,))

def driver_id_by_id_first(driver_id):
    return q1('select id from driver where id<>%s order by id limit 1', (driver_id,))

def driver_id_by_license_no(license_no):
    return q1('select id from driver where license_no=%s', (license_no,))

def driver_id_by_username(username):
    return q1('select id from driver where username=%s', (username,))

def driver_name_status_by_id(driver_id):
    return q1('select driver_name, status from driver where id=%s', (driver_id,))

def driver_status_by_id(driver_id):
    return q1('select status from driver where id=%s', (driver_id,))

def driver_vehicle_plate_by_id(driver_id):
    return q1('select vehicle_plate from driver where id=%s', (driver_id,))

def exception_by_id(exception_id):
    return q1('select task_id tid, exception_type t, exception_desc d, handle_status hs from transport_exception where id=%s', (exception_id,))

def exception_handle_info(exception_id):
    return q1('select handle_status s, handle_result r, handler h from transport_exception where id=%s', (exception_id,))

def exception_handle_result(exception_id):
    return q1('select handle_status, handle_result from transport_exception where id=%s', (exception_id,))

def exception_handle_status_by_id(exception_id):
    return q1('select handle_status s from transport_exception where id=%s', (exception_id,))

def exception_id_by_task_id(task_id):
    return q1('select id from transport_exception where task_id=%s', (task_id,))

def exception_id_by_task_id_latest(task_id):
    return q1('select id from transport_exception where task_id=%s order by id desc limit 1', (task_id,))

def exception_states_by_task(task_id):
    return q('select id, exception_type t, handle_status hs from transport_exception where task_id=%s order by id', (task_id,))

def exception_types_by_task(task_id):
    return q('select exception_type t, handle_status hs from transport_exception where task_id=%s order by id', (task_id,))

def exceptions_by_task(task_id):
    return q('select id, exception_type, handle_status from transport_exception where task_id=%s order by id', (task_id,))

def first_active_goods_no():
    return q1('select goods_no from goods where deleted=0 order by id limit 1')

def first_active_supplier_id():
    return q1('select id from supplier where deleted=0 order by id limit 1')

def first_driver_id():
    return q1('select id from driver order by id limit 1')

def first_goods_id():
    return q1('select id from goods order by id limit 1')

def first_node_code():
    return q1('select node_code from logistics_node order by id limit 1')

def first_node_id():
    return q1('select id from logistics_node order by id limit 1')

def first_permission_id():
    return q1('select id from sys_permission order by id limit 1')

def first_role_id():
    return q1('select id from sys_role order by id limit 1')

def first_route_id():
    return q1('select id from transport_route order by id limit 1')

def first_supplier_id():
    return q1('select id from supplier order by id limit 1')

def first_supplier_row():
    return q1('select id, supplier_name from supplier where deleted=0 and id=1')

def first_two_warehouse_ids():
    return q('select id from warehouse order by id limit 2')

def first_user_id():
    return q1('select id from sys_user order by id limit 1')

def first_vehicle_id():
    return q1('select id from vehicle order by id limit 1')

def first_warehouse_id():
    return q1('select id from warehouse order by id limit 1')

def goods_deleted_by_id(goods_id):
    return q1('select deleted from goods where id=%s', (goods_id,))

def goods_deleted_by_no(goods_no):
    return q1('select deleted from goods where goods_no=%s', (goods_no,))

def goods_full_by_no(goods_no):
    return q1('select goods_name, price, stock, supplier_id, status, deleted from goods where goods_no=%s', (goods_no,))

def goods_id_by_no(goods_no):
    return q1('select id from goods where goods_no=%s', (goods_no,))

def goods_id_stock_by_no(goods_no):
    return q1('select id, stock from goods where goods_no=%s', (goods_no,))

def goods_price_deleted_by_no(goods_no):
    return q1('select price, deleted from goods where goods_no=%s', (goods_no,))

def goods_price_stock_by_no(goods_no):
    return q1('select price, stock from goods where goods_no=%s', (goods_no,))

def goods_price_stock_deleted_by_no(goods_no):
    return q1('select goods_name, price, stock, deleted from goods where goods_no=%s', (goods_no,))

def goods_pricing_by_no(goods_no):
    return q1('select id, supplier_id, price, stock, status from goods where goods_no=%s', (goods_no,))

def goods_status_by_no(goods_no):
    return q1('select status from goods where goods_no=%s', (goods_no,))

def goods_stock_by_id(goods_id):
    return q1('select stock from goods where id=%s', (goods_id,))

def goods_stock_status_by_id(goods_id):
    return q1('select stock, status from goods where id=%s', (goods_id,))

def latest_audit_log():
    return q1('select endpoint, operator, params_digest from sys_audit_log order by id desc limit 1')

def latest_customer_order_amount(username):
    return q1('select o.order_no, o.total_amount from purchase_order o join customer c on c.id=o.customer_id where c.username=%s order by o.id desc limit 1', (username,))

def latest_customer_order_brief(username):
    return q1('select o.id, o.order_no, o.order_status from purchase_order o join customer c on c.id=o.customer_id where c.username=%s order by o.id desc limit 1', (username,))

def latest_customer_order_full(username):
    return q1('select o.id, o.order_no, o.order_status, o.payment_status, o.supplier_id from purchase_order o join customer c on c.id=o.customer_id where c.username=%s order by o.id desc limit 1', (username,))

def latest_customer_order_no(username):
    return q1('select o.order_no from purchase_order o join customer c on c.id=o.customer_id where c.username=%s order by o.id desc limit 1', (username,))

def latest_customer_order_status(username):
    return q1('select o.order_status s from purchase_order o join customer c on c.id=o.customer_id where c.username=%s order by o.id desc limit 1', (username,))

def latest_declaration_no(order_no, remark):
    return q1('select declaration_no from customs_declaration where order_no=%s and remark=%s order by id desc limit 1', (order_no, remark))

def latest_declaration_no_as_n(order_no, remark):
    return q1('select declaration_no n from customs_declaration where order_no=%s and remark=%s order by id desc limit 1', (order_no, remark))

def latest_driver_report(task_id):
    return q1("select status s, current_temp t, current_humidity h from temperature where task_id=%s and remark='司机端上报' order by id desc limit 1", (task_id,))

def latest_driver_report_status(task_id):
    return q1("select status s from temperature where task_id=%s and remark='司机端上报' order by id desc limit 1", (task_id,))

def latest_exception_full(task_id):
    return q1('select exception_type, exception_desc, handle_status from transport_exception where task_id=%s order by id desc limit 1', (task_id,))

def latest_exception_raw(task_id):
    return q1('select id, exception_type, handle_status from transport_exception where task_id=%s order by id desc limit 1', (task_id,))

def latest_exception_state(task_id):
    return q1('select id, exception_type t, handle_status hs from transport_exception where task_id=%s order by id desc limit 1', (task_id,))

def latest_exception_type_handle_raw(task_id):
    return q1('select exception_type, handle_status from transport_exception where task_id=%s order by id desc limit 1', (task_id,))

def latest_exception_with_task(task_id):
    return q1('select exception_type t, exception_desc d, handle_status hs, task_id tid from transport_exception where task_id=%s order by id desc limit 1', (task_id,))

def latest_order_no():
    return q1('select order_no from purchase_order order by id desc limit 1')

def latest_temperature_bounds(task_id):
    return q1('select id, status s, min_temp mi, max_temp ma from temperature where task_id=%s order by id desc limit 1', (task_id,))

def latest_temperature_humidity(task_id):
    return q1('select id, current_humidity h, status s from temperature where task_id=%s order by id desc limit 1', (task_id,))

def latest_temperature_status_humidity(task_id):
    return q1('select status s, current_humidity h from temperature where task_id=%s order by id desc limit 1', (task_id,))

def message_is_read_by_id(message_id):
    return q1('select is_read r from driver_message where id=%s', (message_id,))

def node_by_code(node_code):
    return q1('select node_code, node_name, node_type, location, contact_person, contact_phone, sort_order, remark from logistics_node where node_code=%s', (node_code,))

def node_contact_person_contact_phone_by_code(node_code):
    return q1('select contact_person, contact_phone from logistics_node where node_code=%s', (node_code,))

def node_id_by_code(node_code):
    return q1('select id from logistics_node where node_code=%s', (node_code,))

def node_id_by_id(node_id):
    return q1('select id from logistics_node where id=%s', (node_id,))

def node_name_location_by_code(node_code):
    return q1('select node_name, location from logistics_node where node_code=%s', (node_code,))

def notice_id_by_task_id(task_id):
    return q1('select id from transport_notice where task_id=%s', (task_id,))

def notice_id_by_task_id_latest(task_id):
    return q1('select id from transport_notice where task_id=%s order by id desc limit 1', (task_id,))

def notice_is_read_by_title(title):
    return q1('select is_read from transport_notice where title=%s', (title,))

def order_id_amount_by_no(order_no):
    return q1('select id, total_amount from purchase_order where order_no=%s', (order_no,))

def order_id_by_no(order_no):
    return q1('select id from purchase_order where order_no=%s', (order_no,))

def order_item_goods_num_by_order_no(order_no):
    return q1('select goods_num from purchase_order_item where order_no=%s', (order_no,))

def order_item_goods_num_subtotal_by_order_no(order_no):
    return q1('select goods_num, subtotal from purchase_order_item where order_no=%s', (order_no,))

def order_item_subtotal_goods_num_by_order_no(order_no):
    return q1('select subtotal, goods_num from purchase_order_item where order_no=%s', (order_no,))

def order_item_unit_price_goods_num_by_order_no(order_no):
    return q1('select unit_price, goods_num from purchase_order_item where order_no=%s', (order_no,))

def order_pay_time_by_id(order_id):
    return q1('select pay_time from purchase_order where id=%s', (order_id,))

def order_payment_status_by_id(order_id):
    return q1('select payment_status s from purchase_order where id=%s', (order_id,))

def order_payment_status_pay_time_by_id(order_id):
    return q1('select payment_status, pay_time from purchase_order where id=%s', (order_id,))

def order_remark_by_no(order_no):
    return q1('select remark from purchase_order where order_no=%s', (order_no,))

def order_state_by_no(order_no):
    return q1('select order_status s, payment_status p from purchase_order where order_no=%s', (order_no,))

def order_state_long_by_no(order_no):
    return q1('select order_status os, payment_status ps from purchase_order where order_no=%s', (order_no,))

def order_status_by_id(order_id):
    return q1('select order_status from purchase_order where id=%s', (order_id,))

def order_status_by_no(order_no):
    return q1('select order_status s from purchase_order where order_no=%s', (order_no,))

def order_status_payment_by_id(order_id):
    return q1('select order_status, payment_status from purchase_order where id=%s', (order_id,))

def order_status_payment_remark(order_id):
    return q1('select order_status, payment_status, remark from purchase_order where id=%s', (order_id,))

def order_status_remark_by_no(order_no):
    return q1('select order_status, remark from purchase_order where order_no=%s', (order_no,))

def order_status_short_by_id(order_id):
    return q1('select order_status s from purchase_order where id=%s', (order_id,))

def order_supplier_confirm(order_id):
    return q1('select supplier_confirm_time t, supplier_confirm_by b from purchase_order where id=%s', (order_id,))

def order_supplier_confirm_by_no(order_no):
    return q1('select order_status, supplier_confirm_time, supplier_confirm_by from purchase_order where order_no=%s', (order_no,))

def order_supplier_confirm_time_by_id(order_id):
    return q1('select supplier_confirm_time t from purchase_order where id=%s', (order_id,))

def order_total_amount_by_id(order_id):
    return q1('select total_amount from purchase_order where id=%s', (order_id,))

def order_total_amount_by_no(order_no):
    return q1('select total_amount from purchase_order where order_no=%s', (order_no,))

def order_total_amount_status_by_id(order_id):
    return q1('select total_amount, order_status from purchase_order where id=%s', (order_id,))

def role_by_code(role_code):
    return q1('select id, role_name, role_code, remark from sys_role where role_code=%s', (role_code,))

def role_id_by_code(role_code):
    return q1('select id from sys_role where role_code=%s', (role_code,))

def role_id_by_id(role_id):
    return q1('select id from sys_role where id=%s', (role_id,))

def role_permission_codes(role_id):
    return q('select p.permission_code c from sys_role_permission rp join sys_permission p on p.id=rp.permission_id where rp.role_id=%s', (role_id,))

def role_permission_ids(role_id):
    return q('select permission_id from sys_role_permission where role_id=%s', (role_id,))

def role_remark_by_id(role_id):
    return q1('select remark from sys_role where id=%s', (role_id,))

def route1_name():
    return q1('select route_name from transport_route where id=1')

def route_brief(route_id):
    return q1('select route_name, route_distance, route_status from transport_route where id=%s', (route_id,))

def route_by_name(route_name):
    return q1('select id, route_name, start_point, end_point, route_distance, expected_duration, route_status, waypoints, remark from transport_route where route_name=%s', (route_name,))

def route_id_by_id(route_id):
    return q1('select id from transport_route where id=%s', (route_id,))

def route_id_by_name(route_name):
    return q1('select id from transport_route where route_name=%s', (route_name,))

def route_warehouses(route_name):
    return q1('select id, start_warehouse_id, end_warehouse_id from transport_route where route_name=%s', (route_name,))

def sale_goods_amount_base():
    return q1('select id, price, stock from goods where status=1 and stock>=5 and deleted=0 order by id limit 1')

def sale_goods_brief():
    return q1('select id, goods_name, stock from goods where status=1 and stock>=5 and deleted=0 order by id limit 1')

def sale_goods_name():
    return q1('select id, goods_name from goods where status=1 and stock>=5 and deleted=0 order by id limit 1')

def sale_goods_price():
    return q1('select id, goods_name, price from goods where status=1 and stock>=5 and deleted=0 order by id limit 1')

def supplier_deleted_by_id(supplier_id):
    return q1('select deleted from supplier where id=%s', (supplier_id,))

def supplier_deleted_by_name(supplier_name):
    return q1('select deleted from supplier where supplier_name=%s', (supplier_name,))

def supplier_goods_stock():
    return q1('select id, stock from goods where supplier_id=1 and status=1 and deleted=0 and stock>=5 order by id limit 1')

def supplier_id_by_name(supplier_name):
    return q1('select id from supplier where supplier_name=%s', (supplier_name,))

def supplier_id_by_username(username):
    return q1('select id from supplier where username=%s', (username,))

def supplier_payment_summary(supplier_id):
    return q('select payment_status ps, count(*) c, coalesce(sum(total_amount), 0) amt from purchase_order where supplier_id=%s group by payment_status', (supplier_id,))

def task_brief_by_remark(remark):
    return q1('select id, task_no from transport_task where remark=%s', (remark,))

def task_by_id(task_id):
    return q1('select id, route_id, vehicle_id, driver_id, cargo_type, order_no from transport_task where id=%s', (task_id,))

def task_by_no(task_no):
    return q1('select id, route_id, vehicle_id, driver_id, cargo_type from transport_task where task_no=%s', (task_no,))

def task_by_order_no(order_no):
    return q1('select id, task_no, task_status, driver_id from transport_task where order_no=%s', (order_no,))

def task_id_by_no(task_no):
    return q1('select id from transport_task where task_no=%s', (task_no,))

def task_id_no_list_by_remark(remark):
    return q('select id, task_no from transport_task where remark=%s', (remark,))

def task_id_status_by_order_no(order_no):
    return q1('select id, task_status from transport_task where order_no=%s', (order_no,))

def task_no_by_remark(remark):
    return q1('select task_no from transport_task where remark=%s', (remark,))

def task_no_by_remark_latest(remark):
    return q1('select task_no from transport_task where remark=%s order by id desc limit 1', (remark,))

def task_order_no_by_id(task_id):
    return q1('select order_no from transport_task where id=%s', (task_id,))

def task_refs_by_remark(remark):
    return q('select id, task_no, order_no from transport_task where remark=%s order by id', (remark,))

def task_status_by_id(task_id):
    return q1('select task_status s from transport_task where id=%s', (task_id,))

def task_status_by_no(task_no):
    return q1('select task_status s from transport_task where task_no=%s', (task_no,))

def task_status_remark_by_id(task_id):
    return q1('select task_status, remark from transport_task where id=%s', (task_id,))

def temperature_humidities(task_id):
    return q('select current_humidity from temperature where task_id=%s order by id', (task_id,))

def temperature_locations(task_id):
    return q('select location from temperature where task_id=%s', (task_id,))

def temperature_records_basic(task_id):
    return q('select current_temp, status, min_temp, max_temp from temperature where task_id=%s', (task_id,))

def temperature_records_full(task_id):
    return q('select current_temp t, min_temp mn, max_temp mx, status s, location loc, remark r from temperature where task_id=%s', (task_id,))

def temperature_status_by_task_id(task_id):
    return q1('select status from temperature where task_id=%s', (task_id,))

def temperature_status_counts(task_id):
    return q('select status, count(*) c from temperature where task_id=%s group by status', (task_id,))

def temperature_status_temp(temperature_id):
    return q1('select status s, current_temp t from temperature where id=%s', (temperature_id,))

def unread_message_ids(driver_id):
    return q('select id from driver_message where driver_id=%s and is_read=0', (driver_id,))

def unreferenced_warehouse_id():
    return q1('select id from warehouse where id not in (select coalesce(start_warehouse_id,0) from transport_route) and id not in (select coalesce(end_warehouse_id,0) from transport_route) order by id desc limit 1')

def user_by_username(username):
    return q1('select id, real_name, role_id, status from sys_user where username=%s', (username,))

def user_id_by_id(user_id):
    return q1('select id from sys_user where id=%s', (user_id,))

def user_id_by_username(username):
    return q1('select id from sys_user where username=%s', (username,))

def user_profile(username):
    return q1('select id, real_name, role_id, status, email, phone from sys_user where username=%s', (username,))

def user_real_name_by_username(username):
    return q1('select real_name from sys_user where username=%s', (username,))

def user_role(username):
    return q1('select u.role_id, r.role_name, r.role_code from sys_user u join sys_role r on r.id=u.role_id where u.username=%s', (username,))

def user_role_id_by_id(user_id):
    return q1('select role_id from sys_user where id=%s', (user_id,))

def user_role_id_status_by_id(user_id):
    return q1('select role_id, status from sys_user where id=%s', (user_id,))

def vehicle_by_plate(plate_no):
    return q1('select id, plate_no, vehicle_type, max_load, temp_min, temp_max, vehicle_status, driver_id from vehicle where plate_no=%s', (plate_no,))

def vehicle_driver_id_by_id(vehicle_id):
    return q1('select driver_id from vehicle where id=%s', (vehicle_id,))

def vehicle_driver_id_by_plate_no(plate_no):
    return q1('select driver_id from vehicle where plate_no=%s', (plate_no,))

def vehicle_id_by_plate_no(plate_no):
    return q1('select id from vehicle where plate_no=%s', (plate_no,))

def vehicle_id_status_by_plate_no(plate_no):
    return q1('select id, vehicle_status from vehicle where plate_no=%s', (plate_no,))

def vehicle_status_by_id(vehicle_id):
    return q1('select vehicle_status s from vehicle where id=%s', (vehicle_id,))

def vehicle_type_status_by_id(vehicle_id):
    return q1('select vehicle_type, vehicle_status from vehicle where id=%s', (vehicle_id,))

def wait_order_cancelled(order_id, timeout=10):
    return wait_for("select 1 from purchase_order where id=%s and order_status=4", (order_id,), timeout=timeout)

def wait_order_signed(order_id, timeout=10):
    return wait_for("select 1 from purchase_order where id=%s and order_status=3", (order_id,), timeout=timeout)

def wait_order_signed_by_no(order_no, timeout=10):
    return wait_for("select 1 from purchase_order where order_no=%s and order_status=3", (order_no,), timeout=timeout)

def warehouse1_name():
    return q1('select warehouse_name from warehouse where id=1')

def warehouse_brief_by_name(warehouse_name):
    return q1('select id, warehouse_name, address from warehouse where warehouse_name=%s', (warehouse_name,))

def warehouse_by_name(warehouse_name):
    return q1('select warehouse_name, warehouse_type, address, manager_name, min_temp, max_temp, status from warehouse where warehouse_name=%s', (warehouse_name,))

def warehouse_id_by_name(warehouse_name):
    return q1('select id from warehouse where warehouse_name=%s', (warehouse_name,))

def supplier1_on_sale_goods():
    return q1('select id, goods_name, stock from goods where supplier_id=1 and status=1 and deleted=0 and stock>=5 order by id limit 1')
