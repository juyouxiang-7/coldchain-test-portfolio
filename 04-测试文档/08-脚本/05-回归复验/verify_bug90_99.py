# -*- coding: utf-8 -*-
"""
BUG-90~99 专项验证（R3 数据关联发现）
一次性脚本：自带造数 + 清理，可反复执行

    python _自动化/05-回归复验/verify_bug90_99.py

断言口径：code + 文案 + DB 三对齐
"""
import json
import sys
import time
import urllib.error
import urllib.request

import pymysql

BASE = 'http://localhost:8084'
PWD = ''.join(chr(c) for c in [49, 50, 51, 52, 53, 54])   # 避免终端把字面量改写
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
TAG = 'BG%d-' % int(time.time() % 100000)

RESULTS = []
CREATED = {'goods': [], 'route': [], 'vehicle': [], 'driver': [], 'user': [], 'warehouse': [], 'task': [], 'order': []}


def q(sql, args=None):
    c = pymysql.connect(**DB)
    try:
        with c.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.fetchall()
    finally:
        c.close()


def q1(sql, args=None):
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql, args=None):
    c = pymysql.connect(**DB)
    try:
        with c.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.rowcount
    finally:
        c.close()


class Sess(object):
    def __init__(self):
        self.cookie = None

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(BASE + path, data=data, method=method)
        req.add_header('Content-Type', 'application/json')
        if self.cookie:
            req.add_header('Cookie', self.cookie)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                ck = resp.headers.get('Set-Cookie')
                if ck:
                    self.cookie = ck.split(';')[0]
                return json.loads(resp.read().decode() or '{}')
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode() or '{}')
            except Exception:
                return {'code': e.code, 'msg': 'HTTP %d' % e.code}


def code(r):
    return (r or {}).get('code')


def msg(r):
    return str((r or {}).get('msg') or '')


def check(cid, ok, evidence):
    RESULTS.append((cid, bool(ok), evidence))
    print('  [%s] %-12s %s' % ('PASS' if ok else 'FAIL', cid, evidence))


ADMIN = Sess()


def login():
    r = ADMIN.call('POST', '/api/login', {'username': 'admin', 'password': PWD})
    assert code(r) == 200, 'admin 登录失败: %s' % r


def uniq(p):
    return TAG + p


def cleanup():
    for gid in CREATED['goods']:
        ex('delete from purchase_order_item where goods_id=%s', (gid,))
        ex('delete from goods where id=%s', (gid,))
    for oid in CREATED['order']:
        ono = q1('select order_no from purchase_order where id=%s', (oid,))
        if ono:
            ex('delete from purchase_order_item where order_no=%s', (ono['order_no'],))
            ex('delete from customs_declaration where order_no=%s', (ono['order_no'],))
        ex('delete from purchase_order where id=%s', (oid,))
    for tid in CREATED['task']:
        t = q1('select task_no from transport_task where id=%s', (tid,))
        if t:
            ex('delete from temperature where task_id=%s', (t['task_no'],))
        ex('delete from driver_message where task_id=%s', (tid,))
        ex('delete from transport_monitor where task_id=%s', (tid,))
        ex('delete from transport_task where id=%s', (tid,))
    for rid in CREATED['route']:
        ex('delete from transport_route_node where route_id=%s', (rid,))
        ex('delete from transport_task where route_id=%s', (rid,))
        ex('delete from transport_route where id=%s', (rid,))
    for vid in CREATED['vehicle']:
        ex('delete from transport_task where vehicle_id=%s', (vid,))
        ex('delete from vehicle where id=%s', (vid,))
    for did in CREATED['driver']:
        ex('delete from transport_task where driver_id=%s', (did,))
        ex('delete from driver where id=%s', (did,))
    for uid in CREATED['user']:
        ex('delete from sys_user_permission where user_id=%s', (uid,))
        ex('delete from sys_user where id=%s', (uid,))
    for wid in CREATED['warehouse']:
        ex('delete from transport_route where start_warehouse_id=%s or end_warehouse_id=%s', (wid, wid))
        # 只清本脚本新建的仓库；被订单/任务引用的既有仓库不能删（BUG-95 要验证的正是这个）
        if q1('select count(*) c from purchase_order where warehouse_id=%s', (wid,))['c'] == 0 \
                and q1('select count(*) c from transport_task where warehouse_id=%s', (wid,))['c'] == 0:
            ex('delete from warehouse where id=%s', (wid,))
    ex("delete from customs_declaration where order_no like %s", (TAG + '%',))


def main():
    login()

    # ---------------------------------------------------------------- BUG-90
    print('\n==== BUG-90 新增货物不传库存 ====')
    sup = q1('select id from supplier where deleted=0 order by id limit 1')['id']
    no90 = uniq('G90')
    r = ADMIN.call('POST', '/goods/add', {'goodsNo': no90, 'goodsName': uniq('货90'),
                                          'goodsCategory': '水果', 'supplierId': sup,
                                          'standardTemp': 4, 'status': 1})
    row = q1('select id, stock from goods where goods_no=%s', (no90,))
    if row:
        CREATED['goods'].append(row['id'])
    check('BUG-90 不传 stock 新增货物成功', code(r) == 200 and row is not None,
          'code=%s msg=%s 落库=%s' % (code(r), msg(r)[:30], row is not None))
    check('BUG-90 库存兜底为 0（不再 500）', row is not None and row['stock'] == 0,
          'DB stock=%s（期望 0）' % (row['stock'] if row else None))
    html = urllib.request.urlopen(BASE + '/goods.html', timeout=20).read().decode('utf-8', 'ignore')
    check('BUG-90 前端新增弹窗含库存输入项', 'modalStock' in html,
          'goods.html 含 modalStock=%s' % ('modalStock' in html))

    # ---------------------------------------------------------------- BUG-94
    print('\n==== BUG-94 新建路线丢失起止仓库 ====')
    wh_a = q1('select id, warehouse_name from warehouse order by id limit 1')
    wh_b = q1('select id, warehouse_name from warehouse order by id limit 1 offset 2')
    r = ADMIN.call('POST', '/route/add', {'routeName': uniq('路94'), 'startWarehouseId': wh_a['id'],
                                          'endWarehouseId': wh_b['id'],
                                          'startPoint': 'A点', 'endPoint': 'B点', 'routeStatus': 1})
    row = q1('select id, start_warehouse_id, end_warehouse_id from transport_route where route_name=%s',
             (uniq('路94'),))
    if row:
        CREATED['route'].append(row['id'])
    check('BUG-94 新建路线落起止仓库', code(r) == 200 and row is not None
          and row['start_warehouse_id'] == wh_a['id'] and row['end_warehouse_id'] == wh_b['id'],
          'code=%s DB start=%s end=%s（期望 %s/%s）'
          % (code(r), row['start_warehouse_id'] if row else None,
             row['end_warehouse_id'] if row else None, wh_a['id'], wh_b['id']))
    before = q1('select count(*) c from transport_route where start_warehouse_id=999999')['c']
    r = ADMIN.call('POST', '/route/add', {'routeName': uniq('路94b'), 'startWarehouseId': 999999,
                                          'endWarehouseId': wh_b['id'], 'routeStatus': 1})
    after = q1('select count(*) c from transport_route where start_warehouse_id=999999')['c']
    check('BUG-94 起点仓库不存在返回 400 且不落库',
          code(r) == 400 and before == after and '仓库' in msg(r),
          'code=%s msg=%s 落库增量=%s' % (code(r), msg(r)[:30], after - before))
    r = ADMIN.call('POST', '/route/add', {'routeName': uniq('路94c'), 'startWarehouseId': wh_a['id'],
                                          'endWarehouseId': 999999, 'routeStatus': 1})
    check('BUG-94 终点仓库不存在返回 400', code(r) == 400 and '仓库' in msg(r),
          'code=%s msg=%s' % (code(r), msg(r)[:30]))

    # ---------------------------------------------------------------- BUG-91
    print('\n==== BUG-91 明细引用不存在商品 ====')
    ono91 = uniq('PO91')
    r = ADMIN.call('POST', '/purchase/add', {'orderNo': ono91, 'supplierId': sup,
                                             'warehouseId': wh_a['id'],
                                             'orderTime': '2026-11-21T09:00:00', 'orderStatus': 0})
    o = q1('select id from purchase_order where order_no=%s', (ono91,))
    if o:
        CREATED['order'].append(o['id'])
    r = ADMIN.call('POST', '/item/add', {'orderNo': ono91, 'goodsId': 999999, 'goodsNum': 1, 'unitPrice': 10})
    n = q1('select count(*) c from purchase_order_item where order_no=%s', (ono91,))['c']
    check('BUG-91 商品不存在返回 400 且不落库',
          code(r) == 400 and n == 0 and '商品' in msg(r),
          'code=%s msg=%s 明细数=%s' % (code(r), msg(r)[:30], n))

    # ---------------------------------------------------------------- BUG-92
    print('\n==== BUG-92 任务引用不存在通关司机/车辆 ====')
    rid92 = q1('select id from transport_route where route_status=1 order by id limit 1')['id']
    vid92 = q1('select id from vehicle order by id limit 1')['id']
    did92 = q1('select id from driver order by id limit 1')['id']
    r = ADMIN.call('POST', '/task/add', {'routeId': rid92, 'vehicleId': vid92, 'driverId': did92,
                                         'customsDriverId': 999999, 'cargoType': uniq('任92'),
                                         'requireTemp': 4, 'planStartTime': '2026-12-01T00:00:00',
                                         'planEndTime': '2026-12-02T00:00:00'})
    n1 = q1('select count(*) c from transport_task where cargo_type=%s', (uniq('任92'),))['c']
    check('BUG-92 通关司机不存在返回 400 且不落库',
          code(r) == 400 and n1 == 0 and '通关司机' in msg(r),
          'code=%s msg=%s 落库=%s' % (code(r), msg(r)[:30], n1))
    r = ADMIN.call('POST', '/task/add', {'routeId': rid92, 'vehicleId': vid92, 'driverId': did92,
                                         'customsVehicleId': 999999, 'cargoType': uniq('任92b'),
                                         'requireTemp': 4, 'planStartTime': '2026-12-01T00:00:00',
                                         'planEndTime': '2026-12-02T00:00:00'})
    n2 = q1('select count(*) c from transport_task where cargo_type=%s', (uniq('任92b'),))['c']
    check('BUG-92 通关车辆不存在返回 400 且不落库',
          code(r) == 400 and n2 == 0 and '通关车辆' in msg(r),
          'code=%s msg=%s 落库=%s' % (code(r), msg(r)[:30], n2))

    # ---------------------------------------------------------------- BUG-93
    print('\n==== BUG-93 用户引用不存在角色 ====')
    r = ADMIN.call('POST', '/user/add', {'username': uniq('U93'), 'password': PWD, 'roleId': 999999})
    n = q1('select count(*) c from sys_user where role_id=999999')['c']
    check('BUG-93 角色不存在返回 400 且不落库',
          code(r) == 400 and n == 0 and '角色' in msg(r),
          'code=%s msg=%s 落库=%s' % (code(r), msg(r)[:30], n))

    # ---------------------------------------------------------------- BUG-95
    print('\n==== BUG-95 删除被引用记录的错误码 ====')
    wh95 = q1('select id from warehouse where id not in (select coalesce(start_warehouse_id,0) from transport_route) '
              'and id not in (select coalesce(end_warehouse_id,0) from transport_route) order by id desc limit 1')
    if wh95:
        wid = wh95['id']   # 既有仓库，仅借用验证「被引用不可删」，不纳入清理清单
        route95 = ADMIN.call('POST', '/route/add', {'routeName': uniq('路95'), 'startWarehouseId': wid,
                                                    'endWarehouseId': wid, 'routeStatus': 1})
        r95 = q1('select id from transport_route where route_name=%s', (uniq('路95'),))
        if r95:
            CREATED['route'].append(r95['id'])
        r = ADMIN.call('DELETE', '/warehouse/%d' % wid)
        alive = q1('select count(*) c from warehouse where id=%s', (wid,))['c']
        check('BUG-95 删除被路线引用的仓库返回 409',
              code(r) == 409 and alive == 1,
              'code=%s msg=%s 仓库仍在=%s' % (code(r), msg(r)[:40], alive == 1))
        check('BUG-95 409 文案说明「被引用」而非系统故障',
              '引用' in msg(r) or '约束' in msg(r),
              'msg=%s' % msg(r)[:50])

    # ---------------------------------------------------------------- BUG-96
    print('\n==== BUG-96 新增车辆不传状态 ====')
    plate96 = uniq('V96')
    r = ADMIN.call('POST', '/vehicle/add', {'plateNo': plate96, 'vehicleType': '冷藏车',
                                            'tempMin': -25, 'tempMax': 10})
    v96 = q1('select id, vehicle_status from vehicle where plate_no=%s', (plate96,))
    if v96:
        CREATED['vehicle'].append(v96['id'])
    check('BUG-96 不传 vehicleStatus 兜底为 0（空闲）',
          code(r) == 200 and v96 is not None and v96['vehicle_status'] == 0,
          'code=%s DB vehicle_status=%s（期望 0）'
          % (code(r), v96['vehicle_status'] if v96 else None))
    drv96 = q1('select id, driver_name, license_no, phone, status from driver '
               'where (vehicle_plate is null or vehicle_plate=%s) order by id desc limit 1', ('',))
    r = ADMIN.call('PUT', '/vehicle/update', {'id': v96['id'], 'plateNo': plate96, 'vehicleType': '冷藏车',
                                              'driverId': drv96['id'], 'vehicleStatus': 0,
                                              'tempMin': -25, 'tempMax': 10})
    bound = q1('select driver_id from vehicle where id=%s', (v96['id'],))
    check('BUG-96 兜底后可直接绑定司机',
          code(r) == 200 and bound and bound['driver_id'] == drv96['id'],
          'code=%s msg=%s 车辆 driver_id=%s' % (code(r), msg(r)[:30],
                                                bound['driver_id'] if bound else None))
    # 复原：解绑，避免影响后续用例
    ADMIN.call('PUT', '/vehicle/update', {'id': v96['id'], 'plateNo': plate96,
                                          'vehicleType': '冷藏车', 'driverId': None, 'vehicleStatus': 0,
                                          'tempMin': -25, 'tempMax': 10})

    # ---------------------------------------------------------------- BUG-97
    print('\n==== BUG-97 车辆页绑司机的状态口径 ====')
    plate97 = uniq('V97')
    r = ADMIN.call('POST', '/vehicle/add', {'plateNo': plate97, 'vehicleType': '冷藏车',
                                            'tempMin': -25, 'tempMax': 10, 'vehicleStatus': 0})
    v97 = q1('select id from vehicle where plate_no=%s', (plate97,))
    if v97:
        CREATED['vehicle'].append(v97['id'])
    vid97 = v97['id']
    drv97 = q1('select id, driver_name from driver where (vehicle_plate is null or vehicle_plate=%s) '
               'order by id limit 1', ('',))
    # 先置运输中，再从车辆页绑司机
    ADMIN.call('PUT', '/vehicle/update', {'id': vid97, 'plateNo': plate97, 'vehicleType': '冷藏车',
                                          'vehicleStatus': 1, 'tempMin': -25, 'tempMax': 10})
    r = ADMIN.call('PUT', '/vehicle/update', {'id': vid97, 'plateNo': plate97, 'vehicleType': '冷藏车',
                                              'vehicleStatus': 1, 'driverId': drv97['id'],
                                              'tempMin': -25, 'tempMax': 10})
    after = q1('select driver_id, vehicle_status from vehicle where id=%s', (vid97,))
    check('BUG-97 运输中车辆从车辆页绑司机被拒 400',
          code(r) == 400 and '运输中' in msg(r) and after['driver_id'] is None,
          'code=%s msg=%s 车辆 driver_id=%s 状态=%s'
          % (code(r), msg(r)[:36], after['driver_id'], after['vehicle_status']))
    # 置回空闲后应可绑定（确认没过度收紧）
    ADMIN.call('PUT', '/vehicle/update', {'id': vid97, 'plateNo': plate97, 'vehicleType': '冷藏车',
                                          'vehicleStatus': 0, 'tempMin': -25, 'tempMax': 10})
    r = ADMIN.call('PUT', '/vehicle/update', {'id': vid97, 'plateNo': plate97, 'vehicleType': '冷藏车',
                                              'vehicleStatus': 0, 'driverId': drv97['id'],
                                              'tempMin': -25, 'tempMax': 10})
    after2 = q1('select driver_id from vehicle where id=%s', (vid97,))
    check('BUG-97 空闲车辆仍可正常绑司机（未过度收紧）',
          code(r) == 200 and after2['driver_id'] == drv97['id'],
          'code=%s msg=%s driver_id=%s' % (code(r), msg(r)[:30], after2['driver_id']))
    ADMIN.call('PUT', '/vehicle/update', {'id': vid97, 'plateNo': plate97, 'vehicleType': '冷藏车',
                                          'vehicleStatus': 0, 'driverId': None,
                                          'tempMin': -25, 'tempMax': 10})

    # ---------------------------------------------------------------- BUG-98
    print('\n==== BUG-98 逻辑关联存在性校验 ====')
    r = ADMIN.call('POST', '/customs/add', {'orderNo': 'NO-SUCH-ORDER-98', 'cargoName': 'R3货',
                                            'origin': '泰国', 'port': '友谊关', 'customsStatus': 0})
    n = q1('select count(*) c from customs_declaration where order_no=%s', ('NO-SUCH-ORDER-98',))['c']
    check('BUG-98 报关单挂不存在订单返回 400 且不落库',
          code(r) == 400 and n == 0 and '订单' in msg(r),
          'code=%s msg=%s 落库=%s' % (code(r), msg(r)[:30], n))
    r = ADMIN.call('POST', '/customs/add', {'orderNo': '', 'cargoName': 'R3货',
                                            'origin': '泰国', 'port': '友谊关', 'customsStatus': 0})
    check('BUG-98 报关单缺 orderNo 返回 400', code(r) == 400,
          'code=%s msg=%s' % (code(r), msg(r)[:30]))

    # ---------------------------------------------------------------- BUG-99
    print('\n==== BUG-99 统计接口软删口径 ====')
    st = (ADMIN.call('GET', '/stat/all') or {}).get('data') or {}
    db_task = q1('select count(*) c from transport_task where deleted=0')['c']
    db_goods = q1('select count(*) c from goods where deleted=0')['c']
    check('BUG-99 taskCount 与有效数据一致',
          st.get('taskCount') == db_task,
          '接口=%s DB(deleted=0)=%s' % (st.get('taskCount'), db_task))
    check('BUG-99 goodsCount 与有效数据一致',
          st.get('goodsCount') == db_goods,
          '接口=%s DB(deleted=0)=%s' % (st.get('goodsCount'), db_goods))

    # ---------------------------------------------------------------- 汇总
    cleanup()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print('\n===== BUG-90~99 验证：%d/%d 通过 =====' % (passed, len(RESULTS)))
    for cid, ok, ev in RESULTS:
        if not ok:
            print('  FAILED', cid, '|', ev)
    return 0 if passed == len(RESULTS) else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:
        cleanup()
        print('EXCEPTION:', type(e).__name__, e)
        raise
