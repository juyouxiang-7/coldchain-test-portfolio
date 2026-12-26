# -*- coding: utf-8 -*-
"""全链路 E2E 探针：H5 下单 → 后台确认 → 出发 → 温控记录 → 通关放行 → 完成 → 签收 → 溯源
（2026-11-22 用户指令：没有通关放行不得进行下一步——逐关口验证门禁）

用法：python _自动化/04-用例执行/probe_chain_e2e.py
造数前缀 MNCHAIN，自带清理。
"""
import json
import sys
import time
import urllib.request
import urllib.error
import urllib.parse
import http.cookiejar

import pymysql

BASE = 'http://127.0.0.1:8084'
TAG = 'MNCHAIN'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
PASS, FAIL = [], []


def expect(name, ok, detail=''):
    (PASS if ok else FAIL).append(name)
    print('  [%s] %s%s' % ('PASS' if ok else 'FAIL', name, ('  | ' + str(detail)[:120]) if detail else ''))


def cj_request(opener, method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={'Content-Type': 'application/json'})
    try:
        r = opener.open(req, timeout=20)
        return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {'code': e.code, 'msg': 'HTTP %s' % e.code}


def q1(sql, args=None):
    conn = pymysql.connect(**DB)
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute(sql, args or ())
    row = cur.fetchone()
    conn.close()
    return row


def ex(sql, args=None):
    conn = pymysql.connect(**DB)
    cur = conn.cursor()
    cur.execute(sql, args or ())
    conn.commit()
    conn.close()


def cleanup(order_nos=()):
    # 精确清理：C 端订单号（C2026...）不带 TAG 前缀，必须按创建的单号逐单删（先子后父）
    for ono in order_nos:
        ex("delete from temperature where task_id in (select task_no from (select task_no from transport_task where order_no=%s) x)", (ono,))
        ex("delete from trace_record where task_no in (select task_no from (select task_no from transport_task where order_no=%s) x)", (ono,))
        ex("delete from transport_exception where task_id in (select id from (select id from transport_task where order_no=%s) x)", (ono,))
        ex("delete from transport_notice where task_id in (select id from (select id from transport_task where order_no=%s) x)", (ono,))
        ex("delete from transport_task where order_no=%s", (ono,))
        ex("delete from customs_declaration where order_no=%s", (ono,))
        ex("delete from purchase_order_item where order_no=%s", (ono,))
        ex("delete from purchase_order where order_no=%s", (ono,))
    # TAG 前缀类造数（历史版本脚本残留）
    ex("delete from temperature where task_id like %s", (TAG + '%',))
    ex("delete from transport_task where task_no like %s", (TAG + '%',))
    ex("delete from customs_declaration where declaration_no like %s", (TAG + '%',))
    ex("delete from sys_audit_log where operator like %s", (TAG + '%',))
    ex("delete from customer where username like %s", (TAG + '-cc-%',))


def main():
    # 启动先清上一轮残留（记录在临时文件的单号）+ 历史探针 C 端订单
    conn = pymysql.connect(**DB)
    cur = conn.cursor()
    cur.execute("select order_no from purchase_order where remark='C端客户下单' "
                "and (order_no like 'C20261122192100%' or order_no like 'C20261122192122%' or order_no like 'C20261122192142%')")
    prior = [r[0] for r in cur.fetchall()]
    conn.close()
    if prior:
        print('清理上一轮探针残留订单: %s' % prior)
    cleanup(prior)
    stamp = str(int(time.time()))[-6:]

    # ===== 会话 =====
    cj_admin = http.cookiejar.CookieJar()
    admin = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj_admin))
    r = cj_request(admin, 'POST', '/api/login', {'username': 'admin', 'password': _ADMIN})
    assert r.get('code') == 200, 'admin 登录失败: %s' % r
    print('admin 登录成功')

    cj_c = http.cookiejar.CookieJar()
    cust = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj_c))
    cuser = '%s-cc-%s' % (TAG, stamp)
    r = cj_request(cust, 'POST', '/c/register', {'username': cuser, 'password': 'Chain#2026', 'phone': '138%ss' % stamp})
    r = cj_request(cust, 'POST', '/c/login', {'username': cuser, 'password': 'Chain#2026'})
    expect('C端登录', r.get('code') == 200, r.get('msg'))

    # ===== 1. H5 下单 =====
    goods = q1("select id, goods_name, standard_temp from goods where deleted=0 order by id limit 1")
    wh = q1("select id, warehouse_name from warehouse order by id limit 1")
    r = cj_request(cust, 'POST', '/c/order', {'goodsId': goods['id'], 'warehouseId': wh['id'], 'quantity': 1})
    expect('① C端下单成功', r.get('code') == 200, r.get('msg'))
    order_no = (r.get('data') or {}).get('orderNo') if isinstance(r.get('data'), dict) else None
    if not order_no:
        order_no = q1("select order_no from purchase_order where remark like %s order by id desc limit 1", (TAG + '%',))['order_no']
    print('  订单号: %s' % order_no)

    po = q1("select id, order_status, total_amount from purchase_order where order_no=%s", (order_no,))
    expect('② 后台生成采购单(同单号, 待确认)', po is not None and po['order_status'] == 0,
           po and 'status=%s' % po['order_status'])

    # 支付（H5 用户支付 → payment_status=1）
    r = cj_request(cust, 'POST', '/c/order/%d/pay' % po['id'])
    expect('②b C端支付订单', r.get('code') == 200, r.get('msg'))

    # ===== 2. 后台确认（0→1 确认+自动派车） =====
    r = cj_request(admin, 'PUT', '/purchase/update', {'id': po['id'], 'orderStatus': 1})
    expect('③ 后台确认订单(0→1+自动派车)', r.get('code') == 200, r.get('msg'))
    task = q1("select id, task_no, task_status, require_temp, route_id from transport_task where order_no=%s and deleted=0", (order_no,))
    expect('④ 自动派车生成运输任务(待出发)', task is not None and task['task_status'] == 0,
           task and 'task=%s status=%s require_temp=%s' % (task['task_no'], task['task_status'], task['require_temp']))

    tid = task['id']
    tno = task['task_no']
    task_base = {
        'id': tid,
        'routeId': task['route_id'],
        'vehicleId': q1("select vehicle_id v from transport_task where id=%s", (tid,))['v'],
        'driverId': q1("select driver_id d from transport_task where id=%s", (tid,))['d'],
    }

    # ===== 3. 出发（0→1） =====
    r = cj_request(admin, 'PUT', '/task/update', dict(task_base, taskStatus=1))
    expect('⑤ 任务出发(0→1)', r.get('code') == 200, r.get('msg'))
    decl = q1("select id, declaration_no, customs_status from customs_declaration where order_no=%s", (order_no,))
    expect('⑥ 出发自动预生成报关单(待报关)', decl is not None and decl['customs_status'] == 0,
           decl and 'decl=%s status=%s' % (decl['declaration_no'], decl['customs_status']))

    # ===== 4. 过程中温控记录 ×2 =====
    veh = q1("select plate_no from vehicle where id=(select vehicle_id from transport_task where id=%s)", (tid,))
    for i, temp in enumerate([5.0, 4.5]):
        rt = time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(time.time() - (2 - i) * 65))
        r = cj_request(admin, 'POST', '/temperature/add',
                       {'taskId': tno, 'vehiclePlate': veh['plate_no'], 'currentTemp': temp, 'recordTime': rt})
        expect('⑦-%d 温控记录 %.1f°C 入库' % (i + 1, temp), r.get('code') == 200, r.get('msg'))
    n_temp = q1("select count(*) c from temperature where task_id=%s", (tno,))['c']
    expect('⑦ 温控记录数≥3(含出发自动登记)', n_temp >= 3, 'DB=%s' % n_temp)

    # ===== 5.【关口】未通关放行 → 不得进行下一步 =====
    r = cj_request(admin, 'PUT', '/task/update', dict(task_base, taskStatus=2))
    expect('⑧【门禁】报关单待报关 → 任务完成应被拦', r.get('code') == 400 and '通关' in str(r.get('msg', '')), r.get('msg'))

    r = cj_request(admin, 'PUT', '/purchase/update', {'id': po['id'], 'orderStatus': 3})
    expect('⑨【门禁】任务未完成 → 订单标已签收应被拦(BUG-142 守卫)',
           r.get('code') == 400 and '任务' in str(r.get('msg', '')), r.get('msg'))

    # ===== 6.【用户指出的缺口】无报关单路径：删掉报关单再试完成 =====
    ex("delete from customs_declaration where order_no=%s", (order_no,))
    r = cj_request(admin, 'PUT', '/task/update', dict(task_base, taskStatus=2))
    st_now = q1("select task_status s from transport_task where id=%s", (tid,))['s']
    expect('⑩【门禁】无报关单 → 完成也必须被拦（BUG-145 严格口径）',
           r.get('code') == 400 and st_now == 1 and '报关单' in str(r.get('msg', '')),
           'code=%s DB=%s msg=%s' % (r.get('code'), st_now, str(r.get('msg'))[:60]))

    # ===== 7. 通关推进 0→1→2（放行） =====
    r = cj_request(admin, 'POST', '/customs/add',
                   {'declarationNo': '%s-DECL-%s' % (TAG, stamp), 'orderNo': order_no,
                    'goodsName': goods['goods_name'], 'customsStatus': 0})
    if r.get('code') != 200:
        # add 字段不同则直接 DB 建单再走 update
        ex("insert into customs_declaration(declaration_no, order_no, customs_status, remark, create_time, update_time) "
           "values(%s, %s, 0, %s, now(), now())", ('%s-DECL-%s' % (TAG, stamp), order_no, TAG + ' 链路探针'))
    decl = q1("select id, customs_status from customs_declaration where order_no=%s", (order_no,))
    r = cj_request(admin, 'PUT', '/customs/update', {'id': decl['id'], 'customsStatus': 1})
    expect('⑪ 通关 0→1 申报中', r.get('code') == 200, r.get('msg'))
    r = cj_request(admin, 'PUT', '/customs/update', {'id': decl['id'], 'customsStatus': 2})
    expect('⑫ 通关 1→2 放行', r.get('code') == 200, r.get('msg'))

    # ===== 8. 放行后完成 → 签收 → 溯源 =====
    r = cj_request(admin, 'PUT', '/task/update', dict(task_base, taskStatus=2))
    expect('⑬ 放行后任务完成(1→2)', r.get('code') == 200, r.get('msg'))
    po_st = q1("select order_status s from purchase_order where order_no=%s", (order_no,))['s']
    expect('⑭ 任务完成订单停「运输中」待客户收货(BUG-146, 不再自动签收)', po_st == 2,
           'DB order_status=%s' % po_st)

    # ===== 9. C端确认收货（BUG-146） =====
    r = cj_request(cust, 'POST', '/c/order/%d/receive' % po['id'])
    expect('⑯ C端确认收货 → 订单已签收(3)', r.get('code') == 200,
           'code=%s msg=%s' % (r.get('code'), str(r.get('msg'))[:50]))
    po_st = q1("select order_status s from purchase_order where order_no=%s", (order_no,))['s']
    expect('⑯b 订单落地已签收', po_st == 3, 'DB order_status=%s' % po_st)
    r = cj_request(cust, 'POST', '/c/order/%d/receive' % po['id'])
    expect('⑯c 重复确认收货幂等拒绝', r.get('code') == 400, r.get('msg'))

    r = cj_request(admin, 'GET', '/trace/query?taskNo=%s' % urllib.parse.quote(tno))
    n_trace = len((r.get('data') or {}).get('traces') or [])
    expect('⑮ 溯源链可查', r.get('code') == 200 and n_trace > 0, 'traces=%s' % n_trace)

    # ===== 清理 =====
    cleanup([order_no])
    left = q1("select count(*) c from purchase_order where order_no=%s", (order_no,))['c']
    lc = q1("select count(*) c from customer where username like %s", (TAG + '-cc-%',))['c']
    print('\n清理完成，探针订单残留=%d 探针客户残留=%d' % (left, lc))
    print('\n结论：%d PASS / %d FAIL' % (len(PASS), len(FAIL)))
    if FAIL:
        for f in FAIL:
            print('  ✗ %s' % f)
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
