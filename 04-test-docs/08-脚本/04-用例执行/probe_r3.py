# -*- coding: utf-8 -*-
"""R3 探测：19 个物理外键「引用不存在的 id」时各入口的真实行为（一次性工具）

输出 code + msg，用于确定正式用例的断言口径；结束后清理所有探针数据。
"""
import json
import time
import urllib.error
import urllib.request

import pymysql

BASE = 'http://localhost:8084'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
PWD = ''.join(chr(c) for c in [49, 50, 51, 52, 53, 54])
TAG = 'R3PROBE%d' % (int(time.time()) % 100000)


def ex(sql, args=None):
    c = pymysql.connect(**DB)
    try:
        with c.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.rowcount
    finally:
        c.close()


def q1(sql, args=None):
    c = pymysql.connect(**DB)
    try:
        with c.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            return cur.fetchone()
    finally:
        c.close()


class S:
    def __init__(self):
        self.ck = None

    def call(self, m, p, b=None):
        d = json.dumps(b).encode() if b is not None else None
        r = urllib.request.Request(BASE + p, data=d, method=m)
        r.add_header('Content-Type', 'application/json')
        if self.ck:
            r.add_header('Cookie', self.ck)
        try:
            with urllib.request.urlopen(r, timeout=20) as resp:
                ck = resp.headers.get('Set-Cookie')
                if ck:
                    self.ck = ck.split(';')[0]
                return json.loads(resp.read().decode() or '{}')
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode() or '{}')
            except Exception:
                return {'code': e.code}


def main():
    a = S()
    r = a.call('POST', '/api/login', {'username': 'admin', 'password': PWD})
    print('login:', r.get('code'))
    wid = q1("select id from warehouse order by id limit 1")['id']
    gid = q1("select id from goods where deleted=0 order by id limit 1")['id']
    rid = q1("select id from transport_route order by id limit 1")
    rid = rid['id'] if rid else 1
    vid = q1("select id from vehicle order by id limit 1")['id']
    did = q1("select id from driver order by id limit 1")['id']
    print('基线 id: warehouse=%s goods=%s route=%s vehicle=%s driver=%s' % (wid, gid, rid, vid, did))

    # 造一张真实订单供 detail/exception 用
    a.call('POST', '/purchase/add', {'orderNo': TAG + 'PO', 'supplierId': 1, 'warehouseId': wid,
                                     'orderTime': '2026-11-21T09:00:00', 'orderStatus': 0})
    tid = q1("select id from transport_task where deleted=0 order by id limit 1")['id']

    probes = [
        ('goods.supplier_id', 'POST', '/goods/add',
         {'goodsNo': TAG + 'G', 'goodsName': 'R3探针货', 'goodsCategory': '水果', 'supplierId': 999999,
          'standardTemp': 4}),
        ('purchase_order.supplier_id', 'POST', '/purchase/add',
         {'orderNo': TAG + 'P1', 'supplierId': 999999, 'warehouseId': wid,
          'orderTime': '2026-11-21T09:00:00', 'orderStatus': 0}),
        ('purchase_order.warehouse_id', 'POST', '/purchase/add',
         {'orderNo': TAG + 'P2', 'supplierId': 1, 'warehouseId': 999999,
          'orderTime': '2026-11-21T09:00:00', 'orderStatus': 0}),
        ('purchase_order_item.goods_id', 'POST', '/item/add',
         {'orderNo': TAG + 'PO', 'goodsId': 999999, 'goodsNum': 1, 'unitPrice': 10}),
        ('transport_route.start_warehouse_id', 'POST', '/route/add',
         {'routeName': TAG + 'R1', 'startWarehouseId': 999999, 'endWarehouseId': wid}),
        ('transport_route.end_warehouse_id', 'POST', '/route/add',
         {'routeName': TAG + 'R2', 'startWarehouseId': wid, 'endWarehouseId': 999999}),
        ('transport_task.route_id', 'POST', '/task/add',
         {'routeId': 999999, 'vehicleId': vid, 'driverId': did, 'cargoType': 'R3探针',
          'requireTemp': 4, 'planStartTime': '2026-12-01T00:00:00', 'planEndTime': '2026-12-02T00:00:00'}),
        ('transport_task.vehicle_id', 'POST', '/task/add',
         {'routeId': rid, 'vehicleId': 999999, 'driverId': did, 'cargoType': 'R3探针',
          'requireTemp': 4, 'planStartTime': '2026-12-01T00:00:00', 'planEndTime': '2026-12-02T00:00:00'}),
        ('transport_task.driver_id', 'POST', '/task/add',
         {'routeId': rid, 'vehicleId': vid, 'driverId': 999999, 'cargoType': 'R3探针',
          'requireTemp': 4, 'planStartTime': '2026-12-01T00:00:00', 'planEndTime': '2026-12-02T00:00:00'}),
        ('transport_task.customs_driver_id', 'POST', '/task/add',
         {'routeId': rid, 'vehicleId': vid, 'driverId': did, 'customsDriverId': 999999,
          'cargoType': 'R3探针', 'requireTemp': 4,
          'planStartTime': '2026-12-01T00:00:00', 'planEndTime': '2026-12-02T00:00:00'}),
        ('transport_task.customs_vehicle_id', 'POST', '/task/add',
         {'routeId': rid, 'vehicleId': vid, 'driverId': did, 'customsVehicleId': 999999,
          'cargoType': 'R3探针', 'requireTemp': 4,
          'planStartTime': '2026-12-01T00:00:00', 'planEndTime': '2026-12-02T00:00:00'}),
        ('transport_exception.task_id', 'POST', '/exception/add',
         {'taskId': 999999, 'exceptionType': '温度异常', 'exceptionDesc': 'R3探针'}),
        ('vehicle.driver_id', 'POST', '/vehicle/add',
         {'plateNo': TAG + 'V', 'vehicleType': '冷藏车', 'driverId': 999999}),
        ('sys_user.role_id', 'POST', '/user/add',
         {'username': TAG + 'U', 'password': PWD, 'roleId': 999999}),
    ]
    print('\n%-36s %-6s %s' % ('外键', 'code', 'msg'))
    for name, m, p, body in probes:
        r = a.call(m, p, body)
        print('%-36s %-6s %s' % (name, r.get('code'), str(r.get('msg'))[:64]))

    # 无接口的 4 个外键：直接走 DB 插入，看 FK 是否拦住
    print('\n-- 无 Java 接口，DB 直插验证 FK --')
    db_probes = [
        ('transport_route_node.route_id', 'insert into transport_route_node(route_id,node_id) values(999999,1)'),
        ('transport_route_node.node_id', 'insert into transport_route_node(route_id,node_id) values(%d,999999)' % rid),
        ('sys_role_permission.role_id', 'insert into sys_role_permission(role_id,permission_id) values(999999,1)'),
        ('sys_role_permission.permission_id', 'insert into sys_role_permission(role_id,permission_id) values(1,999999)'),
        ('sys_user_permission.user_id', "insert into sys_user_permission(user_id,permission_code) values(999999,'x')"),
    ]
    for name, sql in db_probes:
        try:
            ex(sql)
            print('%-36s 插入成功（FK 未拦截）' % name)
        except Exception as e:
            print('%-36s 被拒: %s' % (name, str(e)[:70]))

    # 清理
    ex("delete from transport_task where cargo_type='R3探针' or cargo_type='R3探针'")
    ex('delete from purchase_order_item where order_no like %s', (TAG + '%',))
    ex('delete from purchase_order where order_no like %s', (TAG + '%',))
    ex('delete from goods where goods_no like %s', (TAG + '%',))
    ex('delete from transport_route where route_name like %s', (TAG + '%',))
    ex('delete from vehicle where plate_no like %s', (TAG + '%',))
    ex('delete from sys_user where username like %s', (TAG + '%',))
    ex('delete from transport_route_node where route_id=999999')
    ex('delete from sys_role_permission where role_id=999999 or permission_id=999999')
    ex('delete from sys_user_permission where user_id=999999')
    print('\n探针数据已清理')


if __name__ == '__main__':
    main()
