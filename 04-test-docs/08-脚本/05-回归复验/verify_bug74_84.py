# -*- coding: utf-8 -*-
"""BUG-74~84 修复复验（重跑）：真实 8084 接口 + MySQL8 断言，逐条独立可重复

用法：
    python _自动化/05-回归复验/verify_bug74_84.py

设计原则：
  1. 每条用例自带数据准备与清理，跑完库回到基线
  2. 断言以 DB 为准，接口返回只作辅助证据（避免"提示成功但没落地"假通过）
  3. BUG-82 会污染内存锁定计数，脚本末尾提示重启应用清零
"""
import json
import sys
import time
import traceback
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
RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(('  [PASS] ' if cond else '  [FAIL] ') + name + (('  | ' + detail) if detail else ''))


def db():
    return pymysql.connect(**DB_CFG)


def q(sql, args=None):
    conn = db()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            return cur.fetchall()
    finally:
        conn.close()


def q1(sql, args=None):
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql, args=None):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.rowcount
    finally:
        conn.close()


class Sess:
    def __init__(self):
        self.cookie = None

    def call(self, method, path, body=None, raw=False):
        data = json.dumps(body).encode('utf-8') if body is not None else None
        req = urllib.request.Request(BASE + path, data=data, method=method)
        req.add_header('Content-Type', 'application/json')
        if self.cookie:
            req.add_header('Cookie', self.cookie)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                ck = resp.headers.get('Set-Cookie')
                if ck:
                    self.cookie = ck.split(';')[0]
                text = resp.read().decode('utf-8')
                if raw:
                    return resp.status, text
                return resp.status, (json.loads(text) if text else {})
        except urllib.error.HTTPError as e:
            text = e.read().decode('utf-8', 'ignore')
            try:
                return e.code, json.loads(text or '{}')
            except Exception:
                return e.code, {'raw': text}
        except Exception as e:
            return -1, {'error': str(e)}

    # 便捷方法
    def get(self, p):
        return self.call('GET', p)

    def post(self, p, b=None):
        return self.call('POST', p, b)

    def put(self, p, b=None):
        return self.call('PUT', p, b)

    def delete(self, p):
        return self.call('DELETE', p)


def login_b(user='admin', pwd=_ADMIN):
    s = Sess()
    st, r = s.post('/api/login', {'username': user, 'password': pwd})
    return s, st, r


def login_c(user='cuser', pwd='c<ADMIN_PASSWORD>'):
    s = Sess()
    st, r = s.post('/c/login', {'username': user, 'password': pwd})
    return s, st, r


# C 端账号：cuser 密码已不可知，复验时注册一次性账号，用完删
CUST = {'user': None, 'pwd': 'c<ADMIN_PASSWORD>'}


def ensure_customer():
    """注册（或复用）本次复验专用客户账号"""
    if CUST['user']:
        return CUST['user'], CUST['pwd']
    name = 'regc%d' % int(time.time() * 1000 % 100000000)
    s = Sess()
    st, r = s.post('/c/register', {'username': name, 'password': CUST['pwd'], 'nickname': '复验客户'})
    if code(r) != 200:
        raise RuntimeError('C 端测试账号注册失败: %s' % msg(r))
    CUST['user'] = name
    print('  [INFO] 已注册复验客户账号: %s' % name)
    return name, CUST['pwd']


def cleanup_customer():
    if CUST['user']:
        ex('delete from purchase_order_item where order_no in (select order_no from purchase_order where customer_id=(select id from customer where username=%s))', (CUST['user'],))
        ex('delete from purchase_order where customer_id=(select id from customer where username=%s)', (CUST['user'],))
        ex('delete from customer where username=%s', (CUST['user'],))
        gone = q1('select count(*) c from customer where username=%s', (CUST['user'],))['c'] == 0
        CUST['user'] = None
        print('  [INFO] 复验客户账号已清理: %s' % gone)


def login_h5(role, user, pwd):
    s = Sess()
    st, r = s.post('/m/auth/login', {'roleType': role, 'username': user, 'password': pwd})
    return s, st, r


def code(r):
    return r.get('code') if isinstance(r, dict) else None


def msg(r):
    return str(r.get('msg') or r.get('message') or '') if isinstance(r, dict) else ''


# ---------------------------------------------------------------- 清理工具
def drop_order(order_id):
    """彻底清掉一条测试订单及其派生物（任务/明细/报关/消息）"""
    o = q1('select order_no from purchase_order where id=%s', (order_id,))
    if not o:
        return
    no = o['order_no']
    tasks = q('select id, task_no from transport_task where order_no=%s', (no,))
    for t in tasks:
        ex('delete from temperature where task_id=%s', (t['task_no'],))  # temperature.task_id 存任务号
        ex('delete from transport_monitor where task_id=%s', (t['id'],))
        ex('delete from driver_message where task_id=%s', (t['id'],))
        ex('delete from transport_notice where task_id=%s', (t['id'],))
    ex('delete from transport_task where order_no=%s', (no,))
    ex('delete from transport_notice where content like %s', ('%' + no + '%',))
    ex('delete from customs_declaration where order_no=%s', (no,))
    ex('delete from purchase_order_item where order_no=%s', (no,))  # 明细按 order_no 关联
    ex('delete from purchase_order where id=%s', (order_id,))


def stock_of(goods_id):
    r = q1('select stock from goods where id=%s', (goods_id,))
    return r['stock'] if r else None


# ---------------------------------------------------------------- BUG-78 / 79
def bug_78_79():
    print('==== BUG-78 /recycle/list 权限 + BUG-79 /user/get 越权 ====')
    sv, st, r = login_b('viewer1', _ADMIN)
    check('viewer1 登录成功', code(r) == 200, 'code=%s' % code(r))

    st, r = sv.get('/recycle/list?type=supplier')
    check('BUG-78 viewer1 /recycle/list 被拒 403', code(r) == 403 or st == 403,
          'http=%s code=%s msg=%s' % (st, code(r), msg(r)))

    st, r = sv.get('/recycle/list?type=goods')
    check('BUG-78 viewer1 /recycle/list?type=goods 被拒 403', code(r) == 403 or st == 403,
          'http=%s code=%s' % (st, code(r)))

    st, r = sv.get('/user/get/1')
    check('BUG-79 viewer1 /user/get/1 被拒 403', code(r) == 403 or st == 403,
          'http=%s code=%s' % (st, code(r)))

    sa, _, _ = login_b()
    st, r = sa.get('/recycle/list?type=goods')
    check('BUG-78 admin /recycle/list 正常 200（注解未过度收紧）', code(r) == 200,
          'code=%s' % code(r))
    st, r = sa.get('/user/get/1')
    check('BUG-79 admin /user/get/1 正常 200', code(r) == 200, 'code=%s' % code(r))
    st, r = sa.get('/user/get/1')
    body = json.dumps(r, ensure_ascii=False)
    check('BUG-79 用户详情密码字段已脱敏', 'password' not in body.lower() or '"password":null' in body.lower() or '***' in body,
          body[:120])


# ---------------------------------------------------------------- BUG-83
def bug_83():
    print('==== BUG-83 司机状态改 off 不再 500（含状态口径校验） ====')
    sa, _, _ = login_b()
    st, r = sa.get('/driver/list')
    drivers = r.get('data') or []
    if not drivers:
        check('BUG-83 司机列表可用', False, '列表为空')
        return

    # 正例：无进行中任务、无车辆绑定的司机
    ongoing_ids = {x['driver_id'] for x in q('select distinct driver_id from transport_task where deleted=0 and task_status in (0,1)')}
    free = [d for d in drivers if d.get('id') not in ongoing_ids and not d.get('vehiclePlate')]
    if not free:
        free = [d for d in drivers if d.get('id') not in ongoing_ids]
    if not free:
        check('BUG-83 存在可测司机', False, '无空闲司机')
        return
    d = free[0]
    old = d.get('status')
    payload = dict(d)
    payload['status'] = 'off'
    st, r = sa.put('/driver/update', payload)
    check('BUG-83 空闲司机改 off 返回 200（修复前 BindingException 500）', code(r) == 200,
          'driverId=%s code=%s msg=%s' % (d['id'], code(r), msg(r)))
    dbstatus = q1('select status from driver where id=%s', (d['id'],))['status']
    check('BUG-83 状态落库为 off', dbstatus == 'off', 'db=%s' % dbstatus)
    # 还原
    payload['status'] = old
    sa.put('/driver/update', payload)
    check('BUG-83 状态还原', q1('select status from driver where id=%s', (d['id'],))['status'] == old, 'restored=%s' % old)

    # 反例：有进行中任务的司机必须被拒（证明状态数组已是数字口径）
    if ongoing_ids:
        tid = list(ongoing_ids)[0]
        target = next((x for x in drivers if x.get('id') == tid), None)
        if target:
            p2 = dict(target)
            p2['status'] = 'off'
            st, r = sa.put('/driver/update', p2)
            check('BUG-83 有进行中任务的司机改 off 被拒（状态数组数字口径生效）',
                  code(r) != 200 and '未完成的任务' in msg(r),
                  'driverId=%s code=%s msg=%s' % (tid, code(r), msg(r)))


# ---------------------------------------------------------------- BUG-74
def bug_74():
    print('==== BUG-74 审计日志不落明文密码 ====')
    sa, _, _ = login_b()
    uniq = 'AuditReTest_%d' % int(time.time() * 1000 % 1000000)
    pwd = 'PlainPwd_9x7Q!'
    st, r = sa.post('/user/add', {'username': uniq, 'password': pwd, 'realName': '审计复验',
                                  'roleId': 3, 'status': 1})
    check('BUG-74 新增用户成功', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))

    st, r = sa.get('/audit/list')
    body = json.dumps(r, ensure_ascii=False)
    check('BUG-74 审计日志整体无明文密码', pwd not in body, '响应长度=%d' % len(body))

    rows = q("select params_digest from sys_audit_log where endpoint in ('/user/add','/api/login') order by id desc limit 30")
    leaked = [x for x in rows if x['params_digest'] and pwd in x['params_digest']]
    check('BUG-74 DB 中 sys_audit_log 无明文密码', not leaked, '抽查 %d 条' % len(rows))
    masked = [x for x in rows if x['params_digest'] and '***' in x['params_digest']]
    check('BUG-74 敏感字段已打码为 ***', len(masked) > 0, '命中 %d 条' % len(masked))

    # 清理：硬删测试用户 + 相关审计行
    ex("delete from sys_user where username=%s", (uniq,))
    ex("delete from sys_audit_log where endpoint='/user/add' and params_digest like %s", ('%' + uniq + '%',))
    check('BUG-74 测试数据已清理', q1('select count(*) c from sys_user where username=%s', (uniq,))['c'] == 0)


# ---------------------------------------------------------------- BUG-75 / 76
def bug_75_76():
    print('==== BUG-75 拒单级联作废任务 + BUG-76 四步原子性 ====')
    u, p = ensure_customer()
    sc, _, lr = login_c(u, p)
    if code(lr) != 200:
        check('C 端登录（前置）', False, msg(lr))
        return
    goods_id = 9
    base_stock = stock_of(goods_id)
    st, r = sc.post('/c/order', {'goodsId': goods_id, 'warehouseId': 1, 'quantity': 3})
    if code(r) != 200:
        check('BUG-75 造单（前置）', False, 'code=%s msg=%s' % (code(r), msg(r)))
        return
    oid = r['data']['id']
    ono = r['data']['orderNo']
    check('BUG-75 造单成功', True, 'orderId=%s qty=3 stock=%s→%s' % (oid, base_stock, stock_of(goods_id)))
    sc.post('/c/order/%d/pay' % oid)

    sa, _, _ = login_b()
    st, r = sa.put('/purchase/update', {'id': oid, 'orderStatus': 1})
    check('BUG-75 B 端确认订单并自动排任务', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))
    task = q1('select * from transport_task where order_no=%s', (ono,))
    check('BUG-75 已生成关联运输任务', task is not None, 'taskNo=%s' % (task or {}).get('task_no'))
    if not task:
        drop_order(oid)
        return

    ss, st, r = login_h5('supplier', 'supplier1', 'supplier123')
    check('供应商 H5 登录（前置）', code(r) == 200, 'code=%s' % code(r))
    st, r = ss.post('/m/supplier/order/%d/reject' % oid, {'reason': '回归复验-拒单'})
    check('BUG-75 拒单返回「1 个关联任务已作废」（修复前必然漏报）',
          code(r) == 200 and '1 个关联任务已作废' in msg(r), 'code=%s msg=%s' % (code(r), msg(r)))

    o = q1('select order_status,payment_status from purchase_order where id=%s', (oid,))
    t = q1('select task_status,remark from transport_task where id=%s', (task['id'],))
    check('BUG-75 订单状态=4 已取消', o['order_status'] == 4, 'order_status=%s' % o['order_status'])
    check('BUG-75 已付款订单自动退款 payment_status=2', o['payment_status'] == 2, 'payment=%s' % o['payment_status'])
    check('BUG-75 关联任务 status=3 已作废', t['task_status'] == 3, 'task_status=%s remark=%s' % (t['task_status'], t['remark']))
    check('BUG-75 作废备注含订单取消联动', '联动' in (t['remark'] or '') or '取消' in (t['remark'] or ''), str(t['remark']))
    check('BUG-76 库存精确归还（差额为 0）', stock_of(goods_id) == base_stock,
          'stock=%s base=%s' % (stock_of(goods_id), base_stock))

    drop_order(oid)
    check('BUG-75 测试订单已清理', q1('select count(*) c from purchase_order where id=%s', (oid,))['c'] == 0)
    check('BUG-75 商品库存回到基线', stock_of(goods_id) == base_stock,
          'stock=%s base=%s' % (stock_of(goods_id), base_stock))


# ---------------------------------------------------------------- BUG-77
def bug_77():
    print('==== BUG-77 超时关单与库存归还原子性 ====')
    u, p = ensure_customer()
    sc, _, lr = login_c(u, p)
    if code(lr) != 200:
        check('C 端登录（前置）', False, msg(lr))
        return
    goods_id = 9
    base_stock = stock_of(goods_id)
    st, r = sc.post('/c/order', {'goodsId': goods_id, 'warehouseId': 1, 'quantity': 2})
    if code(r) != 200:
        check('BUG-77 造单（前置）', False, 'code=%s msg=%s' % (code(r), msg(r)))
        return
    oid = r['data']['id']
    check('BUG-77 未支付订单已扣库存', stock_of(goods_id) == base_stock - 2,
          'stock=%s base=%s' % (stock_of(goods_id), base_stock))

    ex('update purchase_order set order_time = date_sub(now(), interval 20 minute) where id=%s', (oid,))
    print('  ... 等待超时调度器（每分钟扫描，最多 100s）')
    cancelled = False
    for _ in range(20):
        time.sleep(5)
        o = q1('select order_status,payment_status from purchase_order where id=%s', (oid,))
        if o and o['order_status'] == 4:
            cancelled = True
            break
    check('BUG-77 超时订单被自动关单 status=4', cancelled,
          '最终=%s' % (q1('select order_status from purchase_order where id=%s', (oid,)) or {}))
    check('BUG-77 关单后库存精确归还', stock_of(goods_id) == base_stock,
          'stock=%s base=%s' % (stock_of(goods_id), base_stock))
    o = q1('select payment_status from purchase_order where id=%s', (oid,))
    check('BUG-77 未支付订单不产生退款记录', o and o['payment_status'] == 0, 'payment=%s' % (o or {}).get('payment_status'))
    drop_order(oid)


# ---------------------------------------------------------------- BUG-80
def bug_80():
    print('==== BUG-80 软删商品不可被引用 ====')
    sa, _, _ = login_b()
    g = q1('select id,goods_no,stock from goods where id=16')
    if not g:
        g = q1('select id,goods_no,stock from goods where status=1 and stock>0 limit 1')
    if not g:
        check('BUG-80 存在可测商品', False, '无商品')
        return
    gid = g['id']
    st, r = sa.delete('/goods/%d' % gid)
    check('BUG-80 商品软删除成功', code(r) == 200, 'goodsId=%s code=%s msg=%s' % (gid, code(r), msg(r)))
    check('BUG-80 deleted 标记落库', q1('select deleted from goods where id=%s', (gid,))['deleted'] == 1, 'deleted=1')

    sc, _, lr = login_c(*ensure_customer())
    check('BUG-80 C 端已登录（断言前置）', code(lr) == 200, 'code=%s msg=%s' % (code(lr), msg(lr)))
    st, r = sc.post('/c/order', {'goodsId': gid, 'warehouseId': 1, 'quantity': 1})
    check('BUG-80 软删商品 C 端下单被业务拒绝（非未登录 401）',
          code(r) == 400 and ('商品' in msg(r) or '下架' in msg(r) or '不存在' in msg(r)),
          'code=%s msg=%s' % (code(r), msg(r)))

    st, r = sc.get('/goods/list')
    ids = [x.get('id') for x in (r.get('data') or [])]
    check('BUG-80 软删商品不在 C 端可见列表', gid not in ids, 'count=%d' % len(ids))

    st, r = sa.get('/recycle/list?type=goods')
    st, r = sa.post('/recycle/goods/%d/restore' % gid)
    check('BUG-80 回收站恢复成功', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))
    check('BUG-80 恢复后 deleted=0', q1('select deleted from goods where id=%s', (gid,))['deleted'] == 0, 'deleted=0')


# ---------------------------------------------------------------- BUG-81
def bug_81():
    print('==== BUG-81 导入失败不再误报成功 ====')
    sa, _, _ = login_b()
    new_no = 'REG-B81-%d' % int(time.time() % 1000000)
    rows = [
        {'goodsNo': new_no, 'goodsName': '复验货物', 'goodsCategory': '水果', 'supplierId': 1,
         'standardTemp': 4, 'standardHumidity': 85, 'shelfLife': 30, 'unit': 'kg', 'price': 10, 'stock': 5},
        {'goodsNo': 'FRUIT-001', 'goodsName': '重复编号货物', 'goodsCategory': '水果', 'supplierId': 1,
         'standardTemp': 4, 'standardHumidity': 85, 'shelfLife': 30, 'unit': 'kg', 'price': 10, 'stock': 5},
    ]
    st, r = sa.post('/import/goods', {'rows': rows})
    check('BUG-81 混合行导入返回失败文案', code(r) == 400, 'code=%s msg=%s' % (code(r), msg(r)))
    errs = ((r.get('data') or {}).get('errors') or []) if isinstance(r.get('data'), dict) else []
    check('BUG-81 返回错误行号+原因', len(errs) == 1 and errs[0].get('row') == 2 and 'FRUIT-001' in str(errs[0].get('reason')),
          str(errs))
    check('BUG-81 全量回滚（合法行未入库）', q1('select count(*) c from goods where goods_no=%s', (new_no,))['c'] == 0,
          'goodsNo=%s' % new_no)

    st, html = sa.call('GET', '/import.html', raw=True)
    check('BUG-81 前端 import.html 含 code 判定分支', 'res.data.code === 200' in html, 'html_len=%d' % len(html))
    check('BUG-81 前端含 errors 上屏渲染', 'errors.length' in html and 'e.row' in html, '')


# ---------------------------------------------------------------- BUG-82
def bug_82():
    print('==== BUG-82 三端登录防暴破（5 次锁 10 分钟，按端隔离） ====')
    tag = int(time.time() % 100000)

    # B 端
    u = 'locktest_b_%d' % tag
    codes = []
    for _ in range(5):
        _, _, r = login_b(u, 'wrong-pwd')
        codes.append(code(r))
    check('BUG-82 B 端前 5 次均 401 计数', all(c == 401 for c in codes), str(codes))
    _, _, r = login_b(u, 'wrong-pwd')
    check('BUG-82 B 端第 6 次锁定 423', code(r) == 423, 'code=%s msg=%s' % (code(r), msg(r)))

    # H5 driver
    u2 = 'locktest_drv_%d' % tag
    codes = []
    for _ in range(5):
        _, _, r = login_h5('driver', u2, 'wrong-pwd')
        codes.append(code(r))
    check('BUG-82 H5 司机端前 5 次均 400', all(c == 400 for c in codes), str(codes))
    _, _, r = login_h5('driver', u2, 'wrong-pwd')
    check('BUG-82 H5 司机端第 6 次锁定 423（修复前无锁定）', code(r) == 423, 'code=%s msg=%s' % (code(r), msg(r)))

    # C 端
    u3 = 'locktest_c_%d' % tag
    codes = []
    for _ in range(5):
        _, _, r = login_c(u3, 'wrong-pwd')
        codes.append(code(r))
    check('BUG-82 C 端前 5 次均 400', all(c == 400 for c in codes), str(codes))
    _, _, r = login_c(u3, 'wrong-pwd')
    check('BUG-82 C 端第 6 次锁定 423（修复前无锁定）', code(r) == 423, 'code=%s msg=%s' % (code(r), msg(r)))

    # 隔离性：同一用户名在不同端互不影响
    _, _, r = login_h5('driver', u, 'wrong-pwd')
    check('BUG-82 锁定 key 分端隔离（B 端锁定不影响 H5 同名）', code(r) != 423, 'code=%s' % code(r))

    # 真实账号未被污染
    _, _, r = login_b('admin', _ADMIN)
    check('BUG-82 admin 正常登录未受影响', code(r) == 200, 'code=%s' % code(r))
    u0, p0 = ensure_customer()
    _, _, r = login_c(u0, p0)
    check('BUG-82 C 端正常账号登录未受锁定影响', code(r) == 200, 'code=%s' % code(r))

    # ---- 锁粒度 = 凭证域：跨入口共用同一把锁（防换端口绕过）----
    # sys_user 体系：B 端 3 次 + H5 通关分支 2 次 = 5 次，第 6 次任一端都应 423
    sa, _, _ = login_b()
    su = 'locktest_sys_%d' % tag
    st, r = sa.post('/user/add', {'username': su, 'password': 'LockPwd123', 'realName': '锁域测试',
                                  'roleId': 3, 'status': 1})
    check('BUG-82 造 sys_user 测试账号（前置）', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))
    b_codes = [code(login_b(su, 'wrong-pwd')[2]) for _ in range(3)]
    c_codes = [code(login_h5('customs', su, 'wrong-pwd')[2]) for _ in range(2)]
    check('BUG-82 sys 域跨入口累计计数（B 端 3 + 通关 2）',
          all(c == 401 for c in b_codes) and all(c in (400, 401) for c in c_codes),
          'B=%s customs=%s' % (b_codes, c_codes))
    _, _, r = login_h5('customs', su, 'wrong-pwd')
    check('BUG-82 通关分支与 B 端共用 sys: 锁（第 6 次 423）', code(r) == 423,
          'code=%s msg=%s' % (code(r), msg(r)))
    _, _, r = login_b(su, 'wrong-pwd')
    check('BUG-82 反向验证：B 端同样被锁 423（同一把锁）', code(r) == 423, 'code=%s' % code(r))
    ex('delete from sys_user where username=%s', (su,))

    # customer 体系：/c/login 3 次 + H5 customer 分支 2 次 = 5 次，第 6 次任一端都应 423
    cu = 'locktest_cust_%d' % tag
    Sess().post('/c/register', {'username': cu, 'password': 'LockPwd123', 'nickname': '锁域客户'})
    c1 = [code(login_c(cu, 'wrong-pwd')[2]) for _ in range(3)]
    c2 = [code(login_h5('customer', cu, 'wrong-pwd')[2]) for _ in range(2)]
    check('BUG-82 customer 域跨入口累计计数（C 端 3 + H5 2）',
          all(c == 400 for c in c1) and all(c in (400, 401) for c in c2),
          'C=%s h5=%s' % (c1, c2))
    _, _, r = login_c(cu, 'wrong-pwd')
    check('BUG-82 C 端与 H5 customer 共用 customer: 锁（第 6 次 423）', code(r) == 423,
          'code=%s msg=%s' % (code(r), msg(r)))
    _, _, r = login_h5('customer', cu, 'wrong-pwd')
    check('BUG-82 反向验证：H5 customer 分支同样被锁 423', code(r) == 423, 'code=%s' % code(r))
    ex('delete from customer where username=%s', (cu,))


# ---------------------------------------------------------------- BUG-84
def bug_84():
    print('==== BUG-84 软删供应商不可登录 H5 ====')
    sa, _, _ = login_b()
    uname = 'regsup_%d' % int(time.time() % 1000000)
    st, r = sa.post('/supplier/add', {'supplierName': '复验供应商_%s' % uname, 'contactPerson': '张复验',
                                     'phone': '13800009999', 'address': '测试地址', 'businessScope': '水果'})
    check('BUG-84 造供应商（前置）', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))
    sup = q1('select id from supplier where supplier_name=%s order by id desc limit 1', ('复验供应商_%s' % uname,))
    if not sup:
        check('BUG-84 供应商入库', False, '未查到')
        return
    sid = sup['id']
    # 复制 supplier1 的密码哈希开通 H5 账号
    h = q1("select password from supplier where username='supplier1'")['password']
    ex("update supplier set username=%s, password=%s, status=1 where id=%s", (uname, h, sid))

    _, _, r = login_h5('supplier', uname, 'supplier123')
    check('BUG-84 开通后可正常登录 H5', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))

    st, r = sa.delete('/supplier/%d' % sid)
    check('BUG-84 供应商软删除成功', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))
    _, _, r = login_h5('supplier', uname, 'supplier123')
    check('BUG-84 软删供应商登录被拒（修复前可登录）', code(r) in (400, 403),
          'code=%s msg=%s' % (code(r), msg(r)))

    st, r = sa.post('/recycle/supplier/%d/restore' % sid)
    check('BUG-84 回收站恢复成功', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))
    _, _, r = login_h5('supplier', uname, 'supplier123')
    check('BUG-84 恢复后可再次登录', code(r) == 200, 'code=%s msg=%s' % (code(r), msg(r)))

    ex('delete from supplier where id=%s', (sid,))
    check('BUG-84 测试供应商已清理', q1('select count(*) c from supplier where id=%s', (sid,))['c'] == 0)


SECTIONS = [
    ('BUG-78/79', bug_78_79),
    ('BUG-83', bug_83),
    ('BUG-74', bug_74),
    ('BUG-75/76', bug_75_76),
    ('BUG-77', bug_77),
    ('BUG-80', bug_80),
    ('BUG-81', bug_81),
    ('BUG-84', bug_84),
    ('BUG-82', bug_82),   # 放最后：会污染内存锁定计数
]


def main():
    print('目标: %s' % BASE)
    for name, fn in SECTIONS:
        try:
            fn()
        except Exception:
            print('  [ERROR] %s 执行异常' % name)
            traceback.print_exc()
            RESULTS.append((name + ' 执行异常', False, 'exception'))
        print('')

    try:
        cleanup_customer()
    except Exception:
        traceback.print_exc()

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print('===== 汇总: %d/%d PASS =====' % (passed, len(RESULTS)))
    for n, ok, d in RESULTS:
        if not ok:
            print('  FAILED: %s | %s' % (n, d))
    print('\n注意：BUG-82 已写入内存锁定计数，复验结束后重启应用清零。')
    return 0 if passed == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())
