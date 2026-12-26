# -*- coding: utf-8 -*-
"""REL-058 修复复验：任务引用的订单号必须存在（逻辑关联补业务层校验）

用法：
    python _自动化/05-回归复验/verify_rel058.py

背景：
    transport_task.order_no → purchase_order.order_no 是逻辑关联，DB 无外键。
    原 /task/add、/task/update 都不校验，任务能挂在不存在的订单上 →
    出发时订单状态静默不流转、溯源 task_no↔order_no 断链、订单维度统计无处归属。

覆盖：
  V1 add 传不存在的订单号 → 400 + 文案含该单号
  V2 add 不传订单号 → 200（存量无订单任务不能被拦死）
  V3 add 传真实订单号 → 200
  V4 update 改成不存在的订单号 → 400
  V5 update 不改订单号（保留原值）→ 200（不能误伤正常改单）

设计：造数打 TAG 标记，结束时按 TAG 物理删除任务及其子表。
"""
import sys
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
TAG = 'REL058验证'
FAKE = 'PO-NOT-EXIST-9527'
RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(('  [PASS] ' if cond else '  [FAIL] ') + name + (('  | ' + detail) if detail else ''))


def db():
    return pymysql.connect(**DB_CFG)


def q1(sql, args=None):
    conn = db()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            rows = cur.fetchall()
            return rows[0] if rows else None
    finally:
        conn.close()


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
        import http.cookiejar
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        import json as _json
        data = _json.dumps(body).encode('utf-8') if body is not None else None
        req = urllib.request.Request(BASE + path, data=data,
                                     headers={'Content-Type': 'application/json'}, method=method)
        try:
            resp = self.opener.open(req, timeout=15)
            return resp.getcode(), _parse(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, _parse(e.read())
        except Exception as e:  # noqa: BLE001
            return 0, {'code': -1, 'msg': str(e)}

    def post(self, p, b=None):
        return self.call('POST', p, b)

    def put(self, p, b=None):
        return self.call('PUT', p, b)


def _parse(raw):
    try:
        import json as _json
        return _json.loads(raw.decode('utf-8'))
    except Exception:  # noqa: BLE001
        return {'code': -2, 'msg': raw[:120]}


def base_payload(**kw):
    p = {'routeId': 1, 'vehicleId': 1, 'driverId': 1, 'cargoType': TAG,
         'requireTemp': 4, 'planStartTime': '2026-12-05T08:00:00',
         'planEndTime': '2026-12-05T20:00:00', 'taskStatus': 0, 'remark': TAG}
    p.update(kw)
    return p


def main():
    print('=' * 60)
    print('REL-058 复验：任务订单号存在性校验')
    print('=' * 60)

    s = Sess()
    st, body = s.post('/api/login', {'username': 'admin', 'password': _ADMIN})
    if body.get('code') != 200:
        raise SystemExit('登录失败，终止')

    # V1 不存在订单号 → 400
    st, body = s.post('/task/add', base_payload(orderNo=FAKE))
    msg = str(body.get('msg') or '')
    check('V1 add 不存在的订单号被拒（400 + 文案含单号）',
          body.get('code') == 400 and FAKE in msg, 'code=%s msg=%s' % (body.get('code'), msg))

    # V2 不传订单号 → 200（存量兼容）
    st, body = s.post('/task/add', base_payload())
    check('V2 add 不传订单号仍可建（兼容存量无订单任务）', body.get('code') == 200,
          'code=%s msg=%s' % (body.get('code'), body.get('msg')))

    # V3 真实订单号 → 200
    real = q1('select order_no from purchase_order where order_no not like %s order by id desc limit 1',
              ('%NOT-EXIST%',))['order_no']
    st, body = s.post('/task/add', base_payload(orderNo=real))
    check('V3 add 真实订单号可建（正常路径不被误拦）', body.get('code') == 200,
          'orderNo=%s code=%s' % (real, body.get('code')))

    # 取本次造的任务（最新一条带 TAG 的）
    task = q1('select id, task_no, order_no from transport_task where remark=%s order by id desc limit 1', (TAG,))
    if not task:
        raise SystemExit('未取到造数任务，V4/V5 跳过')
    print('  造数任务：id=%s task_no=%s order_no=%s' % (task['id'], task['task_no'], task['order_no']))

    # V4 update 改成不存在订单号 → 400
    st, body = s.put('/task/update', base_payload(id=task['id'], orderNo=FAKE))
    msg = str(body.get('msg') or '')
    check('V4 update 改成不存在的订单号被拒（400）',
          body.get('code') == 400 and FAKE in msg, 'code=%s msg=%s' % (body.get('code'), msg))

    # V5 update 保留原订单号 → 200
    st, body = s.put('/task/update', base_payload(id=task['id'], orderNo=task['order_no']))
    check('V5 update 保留原订单号正常通过（不误伤改单）', body.get('code') == 200,
          'code=%s msg=%s' % (body.get('code'), body.get('msg')))


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        pass
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        RESULTS.append(('运行时异常', False, ''))
    finally:
        # 清理：按 TAG 删任务及子表（温度可能由出发联动生成）
        try:
            rows = []
            conn = db()
            with conn.cursor(pymysql.cursors.DictCursor) as cur:
                cur.execute('select id, task_no from transport_task where remark=%s', (TAG,))
                rows = cur.fetchall()
            conn.close()
            if rows:
                ids = ','.join(str(r['id']) for r in rows)
                nos = ','.join("'%s'" % r['task_no'] for r in rows)
                for sql in ('delete from temperature where task_id in (%s)' % nos,
                            'delete from transport_exception where task_id in (%s)' % ids,
                            'delete from transport_notice where task_id in (%s)' % ids,
                            'delete from driver_message where task_id in (%s)' % ids,
                            'delete from transport_monitor where task_id in (%s)' % ids,
                            'delete from trace_record where task_no in (%s)' % nos,
                            'delete from transport_task where id in (%s)' % ids):
                    ex(sql)
                print('\n[清理] 删除 %d 个造数任务及其子表' % len(rows))
        except Exception as e:  # noqa: BLE001
            print('[清理失败]', e)
        ok = sum(1 for _, p, _ in RESULTS if p)
        print('-' * 60)
        print('结果：%d/%d 通过' % (ok, len(RESULTS)))
        for n, p, dt in RESULTS:
            if not p:
                print('  [未通过] %s | %s' % (n, dt))
        sys.exit(0 if ok == len(RESULTS) and RESULTS else 1)
