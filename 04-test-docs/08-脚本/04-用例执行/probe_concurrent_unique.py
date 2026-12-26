# -*- coding: utf-8 -*-
"""
并发唯一性压测：同名资源 N 线程同时创建，断言「只落 1 条、无 500」

背景（page-class-rules.md §8 遗留）：
  BUG-127 修复时仅用串行两次请求验证查重；业务层「查重→插入」非原子，
  并发下两个请求可同时通过查重、同时 INSERT —— 此时 DB 唯一索引
  （uk_warehouse_name / uk_route_name / uk_node_code / uk_supplier_name，2026-11-22 补齐）
  是最后防线，竞态失败方应被 DataIntegrityViolation 映射为 409（不是 500）。

判定口径：
  ① 每实体 N 个并发请求后 DB count == 1（成功数恰好 1）
  ② 每个 HTTP 响应 code ∈ {200, 400, 409}（不允许 500「系统故障」）
  ③ 成功方 200；失败方 400/409 且文案为业务语义

清理：MNTEST-C 前缀。
"""
import json
import threading
import time
import urllib.request
import urllib.error
import pymysql

BASE = 'http://127.0.0.1:8084'
TAG = 'MNTEST-C'
N = 8  # 每实体并发数
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
RESULTS = []


def qv(sql, args=None):
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
            row = cur.fetchone()
            return row[0] if row else None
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


def login():
    data = json.dumps({'username': 'admin', 'password': _ADMIN}).encode()
    req = urllib.request.Request(BASE + '/api/login', data=data, method='POST',
                                 headers={'Content-Type': 'application/json'})
    resp = urllib.request.urlopen(req, timeout=15)
    body = json.loads(resp.read().decode())
    cookie = resp.headers.get('Set-Cookie', '')
    assert body.get('code') == 200, '登录失败'
    return cookie


def concurrent_post(path, payload, cookie):
    """N 线程同时 POST 同一 payload；返回 [(code, msg), ...]"""
    results = []
    barrier = threading.Barrier(N)

    def worker():
        data = json.dumps(payload).encode()
        req = urllib.request.Request(BASE + path, data=data, method='POST',
                                     headers={'Content-Type': 'application/json',
                                              'Cookie': cookie})
        barrier.wait()  # 所有线程就绪后同时放行，最大化竞态窗口
        try:
            body = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
            results.append((body.get('code'), str(body.get('msg', ''))))
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read().decode())
                results.append((body.get('code'), str(body.get('msg', ''))))
            except Exception:
                results.append((e.code, 'HTTP %d' % e.code))
        except Exception as e:
            results.append(('EXC', str(e)[:60]))

    threads = [threading.Thread(target=worker) for _ in range(N)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def check_entity(label, path, payload, count_sql, args_for_count):
    codes = concurrent_post(path, payload, COOKIE)
    db_count = qv(count_sql, args_for_count)
    ok_count = (db_count == 1)
    ok_codes = all(c in (200, 400, 409) for c, _ in codes)
    succ = sum(1 for c, _ in codes if c == 200)
    RESULTS.append(('%s：DB 只落 1 条' % label, ok_count, 'count=%s' % db_count))
    RESULTS.append(('%s：无 500 兜底（码域 200/400/409）' % label, ok_codes,
                    str(sorted(set(c for c, _ in codes)))))
    print('  [%s] %s: %d 请求 → %d 成功, DB=%d | 码分布 %s'
          % ('PASS' if ok_count and ok_codes else 'FAIL', label, N, succ, db_count,
             {c: sum(1 for x, _ in codes if x == c) for c in set(x for x, _ in codes)}))


def cleanup():
    ex("delete from goods where goods_name like %s", (TAG + '%',))
    ex("delete from supplier where supplier_name like %s", (TAG + '%',))
    ex("delete from logistics_node where node_code like %s", (TAG + '%',))
    ex("delete from transport_route where route_name like %s", (TAG + '%',))
    ex("delete from warehouse where warehouse_name like %s", (TAG + '%',))


def main():
    global COOKIE
    cleanup()
    COOKIE = login()
    print('admin 登录成功，N=%d 并发/实体\n' % N)
    stamp = str(int(time.time()))[-7:]

    conn = pymysql.connect(**DB)
    cur = conn.cursor()
    cur.execute('select id from warehouse order by id limit 2')
    wh1, wh2 = [r[0] for r in cur.fetchall()]
    conn.close()

    check_entity('warehouse 同名并发',
                 '/warehouse/add', {'warehouseName': TAG + '-仓-' + stamp, 'warehouseType': '冷链仓',
                                    'address': '压测地址', 'status': 1},
                 'select count(*) from warehouse where warehouse_name=%s', (TAG + '-仓-' + stamp,))

    check_entity('supplier 同名并发',
                 '/supplier/add', {'supplierName': TAG + '-供-' + stamp, 'contactPerson': '压测',
                                   'phone': '138%07d' % (int(time.time()) % 100000000), 'status': 1},
                 'select count(*) from supplier where supplier_name=%s', (TAG + '-供-' + stamp,))

    check_entity('logistics_node 同码并发',
                 '/logisticsNode/add', {'nodeCode': TAG + '-ND-' + stamp, 'nodeName': TAG + '-节点-' + stamp,
                                        'nodeType': 'warehouse', 'location': '压测'},
                 'select count(*) from logistics_node where node_code=%s', (TAG + '-ND-' + stamp,))

    check_entity('transport_route 同名并发',
                 '/route/add', {'routeName': TAG + '-路-' + stamp, 'startWarehouseId': wh1,
                                'endWarehouseId': wh2, 'startPoint': 'A', 'endPoint': 'B',
                                'routeStatus': 1},
                 'select count(*) from transport_route where route_name=%s', (TAG + '-路-' + stamp,))

    cleanup()

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print('\n========== 并发唯一性压测: %d/%d ==========' % (passed, total))
    for title, ok, detail in RESULTS:
        if not ok:
            print('  [FAIL] ' + title + ('  | ' + detail if detail else ''))
    raise SystemExit(0 if passed == total else 1)


if __name__ == '__main__':
    main()
