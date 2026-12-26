# -*- coding: utf-8 -*-
"""BUG-85 / BUG-88 / BUG-89 + RQ-01 四项改动验证（自带造数与清理，可重复执行）

用法：python _自动化/05-回归复验/verify_rq01_85_89.py
"""
import json
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal, ROUND_HALF_UP

import pymysql

BASE = 'http://localhost:8084'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
GOODS = 9                 # 有库存、状态正常的商品
PWD = ''.join(chr(c) for c in [49, 50, 51, 52, 53, 54])   # 6 位数字密码，避免终端字面量改写
ORDERS = []               # (id, orderNo)
TASKS = []                # task id
EXTRA_ORDER_NOS = []      # 仅按单号清理
ROWS = []


def q1(sql, args=None):
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            return cur.fetchone()
    finally:
        conn.close()


def q(sql, args=None):
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            return cur.fetchall()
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


def code(r):
    return r.get('code') if isinstance(r, dict) else None


def msg(r):
    return str(r.get('msg') or r.get('message') or '') if isinstance(r, dict) else ''


def check(name, ok, detail=''):
    ROWS.append((name, ok, detail))
    print(('  [PASS] ' if ok else '  [FAIL] ') + name + (' | ' + detail if detail else ''))


def login(path, body):
    s = S()
    s.call('POST', path, body)
    return s


def need_customer():
    """优先用 cuser，登录失败则注册一次性客户，返回 (session, 客户id)"""
    s = S()
    r = s.call('POST', '/c/login', {'username': 'cuser', 'password': PWD})
    if code(r) == 200:
        row = q1('select id from customer where username=%s', ('cuser',))
        return s, row['id']
    uname = 'rq01c%d' % int(time.time() % 1000000)
    r = s.call('POST', '/c/register', {'username': uname, 'password': PWD, 'nickname': 'RQ01验证'})
    if code(r) != 200:
        raise SystemExit('客户账号不可用：%s %s / 注册失败：%s' % (r, uname, r))
    row = q1('select id from customer where username=%s', (uname,))
    return s, row['id']


def new_c_order(cust, qty=1):
    r = cust.call('POST', '/c/order', {'goodsId': GOODS, 'warehouseId': 1, 'quantity': qty})
    if code(r) != 200:
        raise SystemExit('C 端下单失败：%s' % r)
    oid, ono = r['data']['id'], r['data']['orderNo']
    ORDERS.append((oid, ono))
    return oid, ono


# ---------------------------------------------------------------- BUG-85
def bug_85(admin, cust):
    print('== BUG-85 订单取消级联作废任务须通知司机 ==')
    oid, ono = new_c_order(cust)
    cust.call('POST', '/c/order/%d/pay' % oid)
    r = admin.call('PUT', '/purchase/update', {'id': oid, 'orderStatus': 1})
    if code(r) != 200:
        check('BUG-85 前置：确认订单生成任务', False, 'code=%s msg=%s' % (code(r), msg(r)[:40]))
        return None
    t = q1('select * from transport_task where order_no=%s and deleted=0', (ono,))
    if not t:
        check('BUG-85 前置：任务已生成', False, '未查到任务')
        return None
    TASKS.append(t['id'])

    r = admin.call('PUT', '/purchase/update', {'id': oid, 'orderStatus': 4})
    ts = q1('select task_status from transport_task where id=%s', (t['id'],))['task_status']
    msgs = q('select title, content from driver_message where task_id=%s', (t['id'],))
    check('BUG-85 订单取消级联：接口 200 且任务作废(3)', code(r) == 200 and ts == 3,
          'code=%s 任务状态=%s 提示=%s' % (code(r), ts, msg(r)[:30]))
    check('BUG-85 级联后司机收到「订单已取消」消息',
          any('取消' in (m['title'] or '') for m in msgs),
          '消息=%s' % [m['title'] for m in msgs])
    return t, t['task_no']


def bug_88(task, task_no):
    print('== BUG-88 溯源导出须含轨迹明细 ==')
    # 造 3 条温度记录（不同节点类型），时间正序
    ex('delete from temperature where task_id=%s', (task_no,))
    rows = [('2026-11-21 08:00:00', '凭祥冷链中心', 4.0, 1),
            ('2026-11-21 12:00:00', '友谊关口岸', 5.2, 1),
            ('2026-11-21 18:00:00', '广州销地仓', 3.6, 1)]
    plate = q1('select plate_no from vehicle where id=%s', (task['vehicle_id'],))
    plate = plate['plate_no'] if plate else ''
    for rt, loc, temp, st in rows:
        ex('insert into temperature(task_id, vehicle_plate, current_temp, min_temp, max_temp, status, '
           'record_time, location, remark) values(%s,%s,%s,-25,10,%s,%s,%s,%s)',
           (task_no, plate, temp, st, rt, loc, 'RQ01验证-' + loc))

    admin = login('/api/login', {'username': 'admin', 'password': PWD})
    qr = admin.call('GET', '/trace/query?taskNo=' + task_no)
    er = admin.call('GET', '/trace/export?taskNo=' + task_no)
    qn = (qr.get('data') or {}).get('traces') or []
    en = (er.get('data') or {}).get('traces') or []
    check('BUG-88 导出 200 且 traces 与查询一致', code(er) == 200 and len(en) == len(qn) == 3,
          '查询节点=%d 导出节点=%d' % (len(qn), len(en)))
    keys = ('title', 'time', 'desc', 'location', 'vehicleNo', 'temperature', 'status', 'type')
    same = bool(en) and all(all(x.get(k) == y.get(k) for k in keys) for x, y in zip(qn, en))
    check('BUG-88 导出节点字段与页面同构', same, '首节点=%s' % (en[0] if en else None))
    check('BUG-88 导出附带 traceCount', (er.get('data') or {}).get('traceCount') == 3,
          'traceCount=%s' % (er.get('data') or {}).get('traceCount'))


# ---------------------------------------------------------------- BUG-89
def bug_89(admin, task):
    print('== BUG-89 新增异常参数校验 ==')
    tid = task['id']
    r1 = admin.call('POST', '/exception/add', {'taskId': tid, 'exceptionType': '温度异常'})
    check('BUG-89 缺 exceptionDesc 返回 400（修复前 500）',
          code(r1) == 400 and '异常描述' in msg(r1), 'code=%s msg=%s' % (code(r1), msg(r1)[:40]))

    r2 = admin.call('POST', '/exception/add',
                    {'taskId': tid, 'exceptionType': '温度异常', 'exceptionDesc': '超' * 600})
    check('BUG-89 描述超 512 字返回 400', code(r2) == 400, 'code=%s msg=%s' % (code(r2), msg(r2)[:40]))

    r3 = admin.call('POST', '/exception/add',
                    {'taskId': tid, 'exceptionType': '温度异常', 'exceptionDesc': 'RQ01验证-正常描述'})
    check('BUG-89 合法入参仍可新增', code(r3) == 200, 'code=%s' % code(r3))
    ex('delete from transport_exception where task_id=%s and exception_desc like %s', (tid, 'RQ01验证%'))


# ---------------------------------------------------------------- RQ-01
def rq01(admin, cust, cust_id):
    print('== RQ-01 金额口径统一 ==')

    # ① 禁止直接删明细
    oid, ono = new_c_order(cust)
    before = q1('select total_amount from purchase_order where id=%s', (oid,))['total_amount']
    r = admin.call('DELETE', '/item/order/%s' % ono)
    n_item = q1('select count(*) c from purchase_order_item where order_no=%s', (ono,))['c']
    after = q1('select total_amount from purchase_order where id=%s', (oid,))['total_amount']
    check('RQ-01① 直接删明细被拒 400 且明细/金额不变',
          code(r) == 400 and n_item == 1 and str(before) == str(after),
          'code=%s msg=%s 明细=%d 金额 %s→%s' % (code(r), msg(r)[:36], n_item, before, after))

    # ③ B 端建单不接收 totalAmount，加明细后自动聚合
    pno = 'RQ01PO%d' % int(time.time() % 1000000)
    EXTRA_ORDER_NOS.append(pno)
    r = admin.call('POST', '/purchase/add', {'orderNo': pno, 'supplierId': 1, 'warehouseId': 1,
                                             'totalAmount': 999, 'orderStatus': 0})
    row = q1('select id, total_amount from purchase_order where order_no=%s', (pno,))
    check('RQ-01③ 新建订单忽略传入金额，初始 0.00',
          code(r) == 200 and row and str(row['total_amount']) == '0.00',
          'code=%s DB 总额=%s' % (code(r), row['total_amount'] if row else None))

    r = admin.call('POST', '/item/add', {'orderNo': pno, 'goodsId': GOODS, 'goodsNum': 10,
                                         'unitPrice': 12.5, 'subtotal': 99999})
    row = q1('select total_amount from purchase_order where order_no=%s', (pno,))
    sub = q1('select subtotal from purchase_order_item where order_no=%s', (pno,))
    check('RQ-01③ 加明细后总额=单价×数量（忽略前端 subtotal）',
          code(r) == 200 and str(row['total_amount']) == '125.00' and str(sub['subtotal']) == '125.00',
          '总额=%s 小计=%s' % (row['total_amount'], sub['subtotal']))

    pid = q1('select id from purchase_order where order_no=%s', (pno,))['id']
    r = admin.call('PUT', '/purchase/update', {'id': pid, 'totalAmount': 888})
    row = q1('select total_amount from purchase_order where order_no=%s', (pno,))
    check('RQ-01③ 订单更新不收金额字段', code(r) == 200 and str(row['total_amount']) == '125.00',
          'code=%s 更新后总额=%s' % (code(r), row['total_amount']))

    # C 端改单后总额按明细重算
    oid2, ono2 = new_c_order(cust, qty=1)
    price = q1('select unit_price from purchase_order_item where order_no=%s', (ono2,))['unit_price']
    r = cust.call('POST', '/c/order/%d/modify' % oid2, {'quantity': 2})
    row = q1('select total_amount from purchase_order where order_no=%s', (ono2,))
    expect = (price * 2).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    check('RQ-01③ C 端改单后总额=Σ明细小计',
          code(r) == 200 and str(row['total_amount']) == str(expect),
          '单价=%s 期望=%s 实际=%s' % (price, expect, row['total_amount']))

    # ② 空明细订单禁止支付 / 确认
    ts = int(time.time() % 1000000)
    empty_no = 'RQ01EMPTY%d' % ts
    ex("insert into purchase_order(order_no,supplier_id,warehouse_id,total_amount,currency,order_status,"
       "order_time,remark,customer_id,payment_status,create_time,update_time) "
       "values(%s,1,1,0,'CNY',0,now(),'RQ01空明细验证',%s,0,now(),now())", (empty_no, cust_id))
    EXTRA_ORDER_NOS.append(empty_no)
    eid = q1('select id from purchase_order where order_no=%s', (empty_no,))['id']
    r = cust.call('POST', '/c/order/%d/pay' % eid)
    check('RQ-01② 空明细订单支付被拒 400',
          code(r) == 400 and '明细' in msg(r), 'code=%s msg=%s' % (code(r), msg(r)[:40]))

    ex('update purchase_order set payment_status=1 where id=%s', (eid,))
    r = admin.call('PUT', '/purchase/update', {'id': eid, 'orderStatus': 1})
    check('RQ-01② 空明细订单确认被拒 400',
          code(r) == 400 and '明细' in msg(r), 'code=%s msg=%s' % (code(r), msg(r)[:40]))


# ---------------------------------------------------------------- 清理
def cleanup():
    for tid in TASKS:
        ex('delete from driver_message where task_id=%s', (tid,))
        ex('delete from transport_monitor where task_id=%s', (tid,))
        ex('delete from transport_exception where task_id=%s', (tid,))
    for oid, ono in ORDERS:
        for t in q('select id, task_no from transport_task where order_no=%s', (ono,)):
            ex('delete from driver_message where task_id=%s', (t['id'],))
            ex('delete from transport_monitor where task_id=%s', (t['id'],))
            ex('delete from temperature where task_id=%s', (t['task_no'],))
        ex('delete from customs_declaration where order_no=%s', (ono,))
        ex('delete from transport_task where order_no=%s', (ono,))
        ex('delete from purchase_order_item where order_no=%s', (ono,))
        ex('delete from purchase_order where id=%s', (oid,))
    for no in EXTRA_ORDER_NOS:
        ex('delete from purchase_order_item where order_no=%s', (no,))
        ex('delete from purchase_order where order_no=%s', (no,))
    # 车辆按任务归一，避免测试留下「在途无任务」
    ex("update vehicle v set vehicle_status = case when exists(select 1 from transport_task t "
       "where t.vehicle_id=v.id and t.task_status in (0,1) and t.deleted=0) then 1 else 0 end")
    # 清理一次性客户账号
    ex("delete from customer where username like %s", ('rq01c%',))
    print('  [清理] 订单/任务/温度/消息/异常已回收，车辆状态已归一')


def main():
    admin = login('/api/login', {'username': 'admin', 'password': PWD})
    if code(admin.call('GET', '/driver/list')) != 200:
        raise SystemExit('admin 登录失败，检查密码')
    cust, cust_id = need_customer()

    got = bug_85(admin, cust)
    if got:
        task, task_no = got
        bug_88(task, task_no)
        bug_89(admin, task)
    rq01(admin, cust, cust_id)

    cleanup()
    passed = sum(1 for _, ok, _ in ROWS if ok)
    print('\n===== 结果：%d/%d 通过 =====' % (passed, len(ROWS)))
    for n, ok, d in ROWS:
        if not ok:
            print('  FAILED:', n, '|', d)
    return 0 if passed == len(ROWS) else 1


if __name__ == '__main__':
    sys.exit(main())
