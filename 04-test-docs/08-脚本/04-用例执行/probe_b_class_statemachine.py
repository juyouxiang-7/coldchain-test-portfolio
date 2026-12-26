# -*- coding: utf-8 -*-
"""
B 类（单据/事务）状态机一致性探针：非法流转 × 4 单据

权威状态机来源（代码 + 文档交叉确认）：
  任务 transport_task.task_status
      0 待执行 / 1 运输中 / 2 已完成 / 3 已取消
      合法：原地、0→1、0→3、1→2、1→3；终态 2/3 不可变
      出处 TransportTaskController.isValidTransition（BUG-16/BUG-37）
  采购 purchase_order.order_status
      0 待确认 / 1 已确认 / 2 运输中 / 3 已签收 / 4 已取消
      **无任何流转校验实现**（PurchaseOrderController 直接 set）
  通关 customs_declaration.customs_status
      0 待报关 / 1 报关中 / 2 放行(终态) / 3 报关受阻   ← BUG-120 统一后的 STATUS_TEXT
      管理页 PUT /customs/update：仅允许原地或前进一步（禁止跳变与回退）
      移动端 POST /m/customs/declaration/{id}/status：0→{1,3} 1→{2,3} 2→{} 3→{0}
      → 两个入口规则不同，本探针专门做交叉对比
  异常 transport_exception.handle_status
      0 未处理 / 1 处理中 / 2 已处理；转 1/2 必填 handleResult（BUG-105）
      无流转方向校验

判定口径（重要）：
  「应允许」的流转必须 200 且 DB 落地；
  「应拒绝」的流转必须 4xx/400 且 DB 未变（防"返回 400 但已落库"）。
  规则本身未定义者标 [NOTE] 行为确认，不计缺陷。

清理：全部 MNTEST-B 前缀，按 异常→通关→采购→任务 顺序删。
"""
import json
import time
import urllib.request
import urllib.error
import pymysql

BASE = 'http://127.0.0.1:8084'
TAG = 'MNTEST-B'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
RESULTS = []
IDS = {}


def q1(sql, args=None):
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            rows = cur.fetchall()
            return rows[0] if rows else None
    finally:
        conn.close()


def ex(sql, args=None):
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
        conn.commit()
    finally:
        conn.close()


class Sess:
    def __init__(self):
        self.cookie = None

    def login(self, u, p):
        st, body, ck = self._req('POST', '/api/login', {'username': u, 'password': p})
        self.cookie = ck
        return body.get('code') == 200

    def _req(self, method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(BASE + path, data=data, method=method,
                                     headers={'Content-Type': 'application/json'})
        if self.cookie:
            req.add_header('Cookie', self.cookie)
        try:
            resp = urllib.request.urlopen(req, timeout=15)
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw else {}), resp.headers.get('Set-Cookie', '')
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                body = json.loads(raw)
            except Exception:
                body = {'raw': raw[:100]}
            return e.code, body, e.headers.get('Set-Cookie', '')

    def put(self, p, d):
        return self._req('PUT', p, d)[:2]

    def post(self, p, d):
        return self._req('POST', p, d)[:2]


def expect(title, cond, detail=''):
    RESULTS.append((title, bool(cond), detail))
    print(('  [PASS] ' if cond else '  [FAIL] ') + title + (('  | ' + detail) if detail else ''))


def note(title, detail):
    RESULTS.append((title, None, detail))
    print('  [NOTE] ' + title + '  | ' + detail)


def brief(body):
    msg = str(body.get('msg') or body.get('raw') or '')[:44]
    return 'code=%s msg=%s' % (body.get('code'), msg)


def cleanup():
    ex("delete from transport_exception where task_id in (select id from transport_task where task_no like %s)",
       (TAG + '%',))
    ex("delete from customs_declaration where declaration_no like %s", (TAG + '%',))
    ex("delete from purchase_order where order_no like %s", (TAG + '%',))
    ex("delete from transport_task where task_no like %s", (TAG + '%',))


def seed():
    """用现有主数据做引用（只读引用，不改基线），单据本体全部 MNTEST-B 打标"""
    rt = q1("select id from transport_route order by id limit 1")['id']
    vh = q1("select id from vehicle order by id limit 1")['id']
    dv = q1("select id from driver order by id limit 1")['id']
    sp = q1("select id from supplier order by id limit 1")['id']
    wh = q1("select id from warehouse order by id limit 1")['id']
    ts = str(int(time.time()))[-6:]

    task_no = '%s-TASK-%s' % (TAG, ts)
    ex("insert into transport_task(task_no,route_id,vehicle_id,driver_id,cargo_type,"
       "require_temp,plan_start_time,plan_end_time,task_status,remark,create_time,update_time,deleted) "
       "values(%s,%s,%s,%s,'冷链',0,now(),now(),0,%s,now(),now(),0)",
       (task_no, rt, vh, dv, TAG + ' 状态机探针'))
    IDS['task'] = q1("select id from transport_task where task_no=%s", (task_no,))['id']

    po_no = '%s-PO-%s' % (TAG, ts)
    ex("insert into purchase_order(order_no,supplier_id,warehouse_id,total_amount,currency,"
       "order_status,order_time,remark,payment_status,create_time,update_time) "
       "values(%s,%s,%s,0,'CNY',0,now(),%s,0,now(),now())",
       (po_no, sp, wh, TAG + ' 状态机探针'))
    IDS['po'] = q1("select id from purchase_order where order_no=%s", (po_no,))['id']
    IDS['po_no'] = po_no

    decl_no = '%s-DECL-%s' % (TAG, ts)
    ex("insert into customs_declaration(declaration_no,order_no,customs_status,remark,create_time,update_time) "
       "values(%s,%s,0,%s,now(),now())", (decl_no, po_no, TAG + ' 状态机探针'))
    IDS['decl'] = q1("select id from customs_declaration where declaration_no=%s", (decl_no,))['id']

    ex("insert into transport_exception(task_id,exception_type,exception_desc,handle_status,"
       "exception_time,create_time,update_time) values(%s,'温度异常',%s,0,now(),now(),now())",
       (IDS['task'], TAG + ' 状态机探针'))
    IDS['exc'] = q1("select id from transport_exception where task_id=%s and exception_desc=%s",
                    (IDS['task'], TAG + ' 状态机探针'))['id']
    print('  造数完成：task=%s po=%s decl=%s exc=%s\n'
          % (IDS['task'], IDS['po'], IDS['decl'], IDS['exc']))


def set_st(table, idv, col, val):
    ex("update %s set %s=%%s where id=%%s" % (table, col), (val, idv))


def main():
    cleanup()
    s = Sess()
    if not s.login('admin', _ADMIN):
        print('登录失败')
        return 1
    print('admin 登录成功')

    # 移动端 /m/customs 用独立拦截器（session.loginCustoms），需按 roleType=customs 重新登录
    sm = Sess()
    st, body, ck = sm._req('POST', '/m/auth/login',
                           {'roleType': 'customs', 'username': 'admin', 'password': _ADMIN})
    sm.cookie = ck
    m_ok = body.get('code') == 200
    print('移动端(customs域) 登录 %s' % ('成功' if m_ok else '失败: %s' % body.get('msg')))
    seed()

    # ================== T. 任务：0→1/3、1→2/3，终态不可变 ==================
    print('=== T 任务状态机（0待执行/1运输中/2已完成/3已取消）===')
    tid = IDS['task']
    task_base = {
        'id': tid,
        'routeId': q1("select route_id r from transport_task where id=%s", (tid,))['r'],
        'vehicleId': q1("select vehicle_id v from transport_task where id=%s", (tid,))['v'],
        'driverId': q1("select driver_id d from transport_task where id=%s", (tid,))['d'],
        'cargoType': '冷链',
    }

    def task_flow(frm, to):
        set_st('transport_task', tid, 'task_status', frm)
        st, body = s.put('/task/update', dict(task_base, taskStatus=to))
        now = q1("select task_status s from transport_task where id=%s", (tid,))['s']
        return body.get('code'), now, body.get('msg') or ''

    c, now, msg = task_flow(0, 1)
    expect('T1 0→1 允许（待执行→运输中）', c == 200 and now == 1, '%s DB=%s' % (brief({'code': c}), now))
    c, now, msg = task_flow(1, 2)
    expect('T2 1→2 允许（运输中→已完成）', c == 200 and now == 2, 'code=%s DB=%s' % (c, now))
    c, now, msg = task_flow(2, 0)
    expect('T3 2→0 应拒绝（终态不可回退）', c == 400 and now == 2,
           'code=%s DB=%s msg=%s' % (c, now, msg[:40]))
    c, now, msg = task_flow(3, 1)
    expect('T4 3→1 应拒绝（已取消不可复活）', c == 400 and now == 3,
           'code=%s DB=%s msg=%s' % (c, now, msg[:40]))
    c, now, msg = task_flow(2, 3)
    expect('T5 2→3 应拒绝（终态之间不可变）', c == 400 and now == 2,
           'code=%s DB=%s msg=%s' % (c, now, msg[:40]))
    c, now, msg = task_flow(0, 2)
    expect('T6 0→2 应拒绝（禁止跳级）', c == 400 and now == 0,
           'code=%s DB=%s msg=%s' % (c, now, msg[:40]))

    # ---- BUG-140（口径A，2026-11-22 手工 S03）：通关放行是签收前置 ----
    # 造数任务原本不挂 order_no（门禁跳过）；此处把任务挂到探针订单上做门禁断言，
    # 测完把 order_no 还原为 NULL，不影响后续段与清理。
    print('\n=== T7~T9 BUG-140 完成门禁：存在报关单必须已放行 ===')
    ex("update transport_task set order_no=%s where id=%s", (IDS['po_no'], tid))
    try:
        c, now, msg = task_flow(1, 2)
        expect('T7 报关单待报关(0) → 1→2 应拒绝', c == 400 and now == 1 and '通关未放行' in msg,
               'code=%s DB=%s msg=%s' % (c, now, msg[:50]))
        set_st('customs_declaration', IDS['decl'], 'customs_status', 3)
        c, now, msg = task_flow(1, 2)
        expect('T8 报关受阻(3) → 1→2 应拒绝且指明受阻', c == 400 and now == 1 and '报关受阻' in msg,
               'code=%s DB=%s msg=%s' % (c, now, msg[:50]))
        set_st('customs_declaration', IDS['decl'], 'customs_status', 2)
        c, now, msg = task_flow(1, 2)
        expect('T9 报关放行(2) → 1→2 允许（口径A 正向）', c == 200 and now == 2,
               'code=%s DB=%s msg=%s' % (c, now, msg[:50]))
    finally:
        ex("update transport_task set order_no=null, task_status=1 where id=%s", (tid,))

    # ================== P. 采购单：无状态机实现 ==================
    print('\n=== P 采购单状态机（0待确认/1已确认/2运输中/3已签收/4已取消）===')
    pid = IDS['po']

    def po_flow(frm, to):
        set_st('purchase_order', pid, 'order_status', frm)
        st, body = s.put('/purchase/update', {'id': pid, 'orderStatus': to})
        now = q1("select order_status s from purchase_order where id=%s", (pid,))['s']
        return body.get('code'), now, body.get('msg') or ''

    c, now, msg = po_flow(0, 1)
    note('P1 0→1 走「确认订单+自动派车」专属流程（非状态直改）',
         'code=%s DB=%s msg=%s；资源不足时拒绝属正确行为，本条断言改为「失败不脏写」'
         % (c, now, msg[:40]))
    expect('P1b 确认失败时订单状态保持不变（事务未脏写）',
           (c == 200 and now == 1) or (c == 400 and now == 0), 'code=%s DB=%s' % (c, now))
    c, now, msg = po_flow(4, 0)
    expect('P2 4→0 应拒绝（已取消不得回到待确认）', c == 400 and now == 4,
           'code=%s DB=%s msg=%s' % (c, now, msg[:36]))
    c, now, msg = po_flow(3, 0)
    expect('P3 3→0 应拒绝（已签收不得回到待确认）', c == 400 and now == 3,
           'code=%s DB=%s msg=%s' % (c, now, msg[:36]))
    c, now, msg = po_flow(2, 1)
    # 2→1 是任务取消后的正常回退（TaskFlowServiceImpl.onTaskCancelled 就把订单从 2 退回 1），
    # 属白名单内的合法流转，不能当缺陷
    expect('P4 2→1 允许（任务取消后订单回退已确认）', c == 200 and now == 1,
           'code=%s DB=%s' % (c, now))
    c, now, msg = po_flow(0, 4)
    expect('P5 0→4 允许（待确认可直接取消）', c == 200 and now == 4, 'code=%s DB=%s' % (c, now))

    # ================== C. 通关：两个入口交叉对比 ==================
    print('\n=== C 通关状态机（0待报关/1报关中/2放行/3报关受阻）===')
    did = IDS['decl']

    def decl_update(frm, to):
        set_st('customs_declaration', did, 'customs_status', frm)
        st, body = s.put('/customs/update',
                         {'id': did, 'customsStatus': to, 'orderNo': IDS['po_no']})
        now = q1("select customs_status s from customs_declaration where id=%s", (did,))['s']
        return body.get('code'), now, body.get('msg') or ''

    def decl_m_api(frm, to, reason=None):
        set_st('customs_declaration', did, 'customs_status', frm)
        payload = {'customsStatus': to}
        if reason is not None:
            payload['rejectReason'] = reason
        st, body = sm.post('/m/customs/declaration/%s/status' % did, payload)
        now = q1("select customs_status s from customs_declaration where id=%s", (did,))['s']
        return body.get('code'), now, body.get('msg') or ''

    c, now, msg = decl_update(0, 1)
    expect('C1 管理页 0→1 允许（前进一步）', c == 200 and now == 1, 'code=%s DB=%s' % (c, now))
    c, now, msg = decl_update(1, 2)
    expect('C2 管理页 1→2 允许（前进一步）', c == 200 and now == 2, 'code=%s DB=%s' % (c, now))
    c, now, msg = decl_update(0, 2)
    expect('C3 管理页 0→2 应拒绝（禁止跳变）', c == 400 and now == 0,
           'code=%s DB=%s msg=%s' % (c, now, msg[:40]))
    c, now, msg = decl_update(2, 1)
    expect('C4 管理页 2→1 应拒绝（放行终态不可回退）', c == 400 and now == 2,
           'code=%s DB=%s msg=%s' % (c, now, msg[:40]))

    c_a, now_a, msg_a = decl_update(0, 3)
    c_b, now_b, msg_b = decl_m_api(0, 3, '查验不合格，需补单证')
    expect('C5 管理页 0→3 应允许（报关受阻）', c_a == 200 and now_a == 3,
           '管理页 code=%s DB=%s msg=%s' % (c_a, now_a, msg_a[:40]))
    expect('C6 移动端 0→3 允许（带驳回原因）——作为 C5 的对照', c_b == 200 and now_b == 3,
           '移动端 code=%s DB=%s' % (c_b, now_b))
    if c_a != c_b:
        note('C7 同一单据两个入口规则不一致',
             '0→3 管理页=%s / 移动端=%s；管理页规则是「只能前进一步」，移动端是 LEGAL_TRANSITIONS 白名单'
             % (c_a, c_b))

    c_a, now_a, _ = decl_update(3, 0)
    c_b, now_b, _ = decl_m_api(3, 0)
    expect('C8 管理页 3→0 应允许（受阻后重新申报）', c_a == 200 and now_a == 0,
           '管理页 code=%s DB=%s' % (c_a, now_a))
    expect('C9 移动端 3→0 允许——作为 C8 的对照', c_b == 200 and now_b == 0,
           '移动端 code=%s DB=%s' % (c_b, now_b))

    c, now, msg = decl_m_api(2, 0)
    expect('C10 移动端 2→0 应拒绝（放行终态）', c == 400 and now == 2,
           'code=%s DB=%s msg=%s' % (c, now, msg[:36]))
    c, now, msg = decl_m_api(0, 2)
    expect('C11 移动端 0→2 应拒绝（禁止跳变）', c == 400 and now == 0,
           'code=%s DB=%s msg=%s' % (c, now, msg[:36]))
    c, now, msg = decl_m_api(0, 3, None)
    expect('C12 移动端 0→3 无驳回原因应拒绝', c == 400 and now == 0,
           'code=%s DB=%s msg=%s' % (c, now, msg[:36]))

    # ================== E. 异常处置：枚举有校验，方向无校验 ==================
    print('\n=== E 异常处置状态机（0未处理/1处理中/2已处理）===')
    eid = IDS['exc']

    def exc_flow(frm, to):
        set_st('transport_exception', eid, 'handle_status', frm)
        payload = {'id': eid, 'handleStatus': to}
        if to != 0:
            payload['handleResult'] = TAG + ' 处置结论'
        st, body = s.put('/exception/update', payload)
        now = q1("select handle_status s from transport_exception where id=%s", (eid,))['s']
        return body.get('code'), now, body.get('msg') or ''

    c, now, msg = exc_flow(0, 1)
    expect('E1 0→1 允许（未处理→处理中）', c == 200 and now == 1, 'code=%s DB=%s' % (c, now))
    c, now, msg = exc_flow(1, 2)
    expect('E2 1→2 允许（处理中→已处理）', c == 200 and now == 2, 'code=%s DB=%s' % (c, now))
    c, now, msg = exc_flow(2, 0)
    expect('E3 2→0 应拒绝（已处理不得回退未处理）', c == 400 and now == 2,
           'code=%s DB=%s msg=%s' % (c, now, msg[:36]))
    c, now, msg = exc_flow(0, 2)
    note('E4 0→2 跳级（未处理直接已处理）当前放行',
         'code=%s DB=%s；一次处置即完成是常见业务，是否允许属需求确认，不计缺陷' % (c, now))
    c, now, msg = exc_flow(0, 9)
    expect('E5 handleStatus=9 应拒绝（枚举校验）', c == 400 and now == 0,
           'code=%s msg=%s' % (c, msg[:40]))

    cleanup()
    print('\n  单据探针已清理（MNTEST-B 前缀）')

    ok = sum(1 for _, r, _ in RESULTS if r is True)
    bad = sum(1 for _, r, _ in RESULTS if r is False)
    print('结论：%d 符合预期 / %d 不符 / %d 观察' % (ok, bad, len(RESULTS) - ok - bad))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
