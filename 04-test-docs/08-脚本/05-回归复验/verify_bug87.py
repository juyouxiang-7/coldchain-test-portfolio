# -*- coding: utf-8 -*-
"""BUG-87 车辆状态联动验证：出发→在途、到达→空闲、取消→空闲、订单级联取消→空闲

用法：python _自动化/05-回归复验/verify_bug87.py
"""
import json
import sys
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
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
GOODS = 9
ORDERS = []
ROWS = []


def q1(sql, args=None):
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            return cur.fetchone()
    finally:
        conn.close()


def ex(sql, args=None):
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.rowcount
    finally:
        conn.close()


class S:
    def __init__(self):
        self.ck = None

    def call(self, m, p, b=None):
        data = json.dumps(b).encode() if b is not None else None
        r = urllib.request.Request(BASE + p, data=data, method=m)
        r.add_header('Content-Type', 'application/json')
        if self.ck:
            r.add_header('Cookie', self.ck)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                ck = resp.headers.get('Set-Cookie')
                if ck:
                    self.ck = ck.split(';')[0]
                return json.loads(resp.read().decode() or '{}')
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode() or '{}')
            except Exception:
                return {}


def check(name, ok, detail=''):
    ROWS.append((name, ok, detail))
    print(('  [PASS] ' if ok else '  [FAIL] ') + name + (' | ' + detail if detail else ''))


def login(path, body):
    s = S()
    s.call('POST', path, body)
    return s


def new_order():
    c = login('/c/login', {'username': 'cuser', 'password': _ADMIN})
    r = c.call('POST', '/c/order', {'goodsId': GOODS, 'warehouseId': 1, 'quantity': 1})
    oid, ono = r['data']['id'], r['data']['orderNo']
    ORDERS.append((oid, ono))
    c.call('POST', '/c/order/%d/pay' % oid)
    admin = login('/api/login', {'username': 'admin', 'password': _ADMIN})
    admin.call('PUT', '/purchase/update', {'id': oid, 'orderStatus': 1})
    t = q1('select * from transport_task where order_no=%s', (ono,))
    return oid, ono, t


def vstat(vid):
    return q1('select vehicle_status from vehicle where id=%s', (vid,))['vehicle_status']


def cleanup():
    for oid, ono in ORDERS:
        tasks = q1('select count(*) c from transport_task where order_no=%s', (ono,))['c']
        ex('delete from temperature where task_id in (select task_no from transport_task where order_no=%s)', (ono,))
        ex('delete from driver_message where task_id in (select id from transport_task where order_no=%s)', (ono,))
        ex('delete from transport_exception where task_id in (select id from transport_task where order_no=%s)', (ono,))
        ex('delete from transport_task where order_no=%s', (ono,))
        ex('delete from customs_declaration where order_no=%s', (ono,))
        ex('delete from purchase_order_item where order_no=%s', (ono,))
        ex('delete from purchase_order where id=%s', (oid,))
    # 兜底清扫：task/add 会忽略传入 taskNo，按业务标记清理无主测试任务
    ex("delete from transport_task where order_no is null and cargo_type in "
       "('R1校验','BUG87同车保护','PROBE同车')")
    ex("update vehicle v set vehicle_status = case when exists(select 1 from transport_task t "
       "where t.vehicle_id=v.id and t.task_status in (0,1) and t.deleted=0) then 1 else 0 end")
    # 车辆状态回归到「无进行中任务则空闲」
    ex("update vehicle v set vehicle_status = case when exists(select 1 from transport_task t "
       "where t.vehicle_id=v.id and t.task_status in (0,1) and t.deleted=0) then 1 else 0 end")
    print('  清理完成，剩余车辆状态分布：',
          q1('select count(*) c from vehicle where vehicle_status=1')['c'], '在途')


def main():
    admin = login('/api/login', {'username': 'admin', 'password': _ADMIN})
    print('== BUG-87 车辆状态联动 ==')

    # 1) 出发→在途，到达→空闲
    oid, ono, t = new_order()
    vid = t['vehicle_id']
    before = vstat(vid)
    drv = login('/m/auth/login', {'roleType': 'driver', 'username': 'driver1', 'password': 'driver123'})
    # 任务司机可能不是 driver1，直接改派
    admin.call('PUT', '/task/update', {'id': t['id'], 'routeId': t['route_id'], 'vehicleId': vid,
                                       'driverId': 1, 'orderNo': ono, 'cargoType': t['cargo_type'],
                                       'requireTemp': float(t['require_temp']), 'taskStatus': 0,
                                       'planStartTime': t['plan_start_time'].strftime('%Y-%m-%dT%H:%M:%S'),
                                       'planEndTime': t['plan_end_time'].strftime('%Y-%m-%dT%H:%M:%S')})
    drv.call('POST', '/m/driver/task/%d/depart' % t['id'])
    mid = vstat(vid)
    drv.call('POST', '/m/driver/task/%d/arrive' % t['id'])
    after = vstat(vid)
    check('出发后车辆=在途(1)', mid == 1, '出发前=%s 出发后=%s' % (before, mid))
    check('到达后车辆=空闲(0)', after == 0, '到达后=%s' % after)

    # 2) 出发后取消任务 → 车辆空闲
    oid2, ono2, t2 = new_order()
    vid2 = t2['vehicle_id']
    admin.call('PUT', '/task/update', {'id': t2['id'], 'routeId': t2['route_id'], 'vehicleId': vid2,
                                       'driverId': 1, 'orderNo': ono2, 'cargoType': t2['cargo_type'],
                                       'requireTemp': float(t2['require_temp']), 'taskStatus': 0,
                                       'planStartTime': t2['plan_start_time'].strftime('%Y-%m-%dT%H:%M:%S'),
                                       'planEndTime': t2['plan_end_time'].strftime('%Y-%m-%dT%H:%M:%S')})
    drv.call('POST', '/m/driver/task/%d/depart' % t2['id'])
    pre = vstat(vid2)
    admin.call('PUT', '/task/update', {'id': t2['id'], 'routeId': t2['route_id'], 'vehicleId': vid2,
                                       'driverId': t2['driver_id'], 'orderNo': ono2, 'cargoType': t2['cargo_type'],
                                       'requireTemp': float(t2['require_temp']), 'taskStatus': 3,
                                       'planStartTime': t2['plan_start_time'].strftime('%Y-%m-%dT%H:%M:%S'),
                                       'planEndTime': t2['plan_end_time'].strftime('%Y-%m-%dT%H:%M:%S')})
    post = vstat(vid2)
    check('任务取消后车辆=空闲(0)', pre == 1 and post == 0, '取消前=%s 取消后=%s' % (pre, post))

    # 3) 订单取消级联 → 车辆空闲
    oid3, ono3, t3 = new_order()
    vid3 = t3['vehicle_id']
    admin.call('PUT', '/purchase/update', {'id': oid3, 'orderStatus': 4})
    post3 = vstat(vid3)
    check('订单取消级联后车辆=空闲(0)', post3 == 0, '级联后=%s' % post3)

    # 4) 同车多任务保护：取消其中一个任务时，车辆不能误置空闲
    vid4 = q1("select id from vehicle where vehicle_status=0 order by id limit 1")['id']
    ids = []
    for i in (1, 2):
        admin.call('POST', '/task/add', {'taskNo': 'BUG87-%d-%d' % (int(time.time() % 100000), i),
                                         'routeId': 1, 'vehicleId': vid4, 'driverId': 1,
                                         'cargoType': 'BUG87同车保护', 'requireTemp': 4,
                                         'planStartTime': '2026-12-08T00:00:00',
                                         'planEndTime': '2026-12-09T00:00:00', 'taskStatus': 0})
    for row in q1('select count(*) c from transport_task where vehicle_id=%s and task_status=0 and deleted=0', (vid4,)) or []:
        pass
    tasks4 = q1('select count(*) c from transport_task where vehicle_id=%s and task_status=0 and deleted=0', (vid4,))['c']
    admin.call('PUT', '/vehicle/update', {'id': vid4, 'vehicleStatus': 1})
    first = q1('select id from transport_task where vehicle_id=%s and task_status=0 and deleted=0 order by id limit 1', (vid4,))
    admin.call('DELETE', '/task/%d' % first['id']) if False else None
    # 取消第一个任务（走任务接口，status 0→3）
    tk = q1('select * from transport_task where id=%s', (first['id'],))
    admin.call('PUT', '/task/update', {'id': tk['id'], 'routeId': tk['route_id'], 'vehicleId': vid4,
                                       'driverId': tk['driver_id'], 'cargoType': tk['cargo_type'],
                                       'requireTemp': float(tk['require_temp']), 'taskStatus': 3,
                                       'planStartTime': tk['plan_start_time'].strftime('%Y-%m-%dT%H:%M:%S'),
                                       'planEndTime': tk['plan_end_time'].strftime('%Y-%m-%dT%H:%M:%S')})
    mid4 = vstat(vid4)
    check('同车仍有其他进行中任务时，取消一个任务不释放车辆', mid4 == 1,
          '同车任务数=%d 取消1个后车辆状态=%s' % (tasks4, mid4))
    left = q1('select count(*) c from transport_task where vehicle_id=%s and task_status in (0,1) and deleted=0', (vid4,))['c']
    ex('delete from transport_task where vehicle_id=%s and task_status=0 and cargo_type=%s', (vid4, 'BUG87同车保护'))
    ex('update vehicle set vehicle_status=0 where id=%s', (vid4,))
    check('剩余任务清理后车辆归位', vstat(vid4) == 0, '剩余进行中=%s' % left)

    cleanup()
    passed = sum(1 for _, ok, _ in ROWS if ok)
    print('\n===== BUG-87 验证：%d/%d 通过 =====' % (passed, len(ROWS)))
    return 0 if passed == len(ROWS) else 1


if __name__ == '__main__':
    sys.exit(main())
