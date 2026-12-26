# -*- coding: utf-8 -*-
"""RQ-04 A / RQ-06① 接口契约复验（服务端分页 + 审计时间范围）

用法：
    python _自动化/05-回归复验/verify_rq04_06_api.py

为什么单独补这个脚本：
    UI 层 test_21 只证明「页面能翻页、能筛」，证明不了接口契约本身
    （size 越界怎么处理、countQuery 与 pageQuery 是否同 where、时间边界含不含头尾）。
    RQ 改动只跑 UI 等于没有接口级证据。

覆盖契约（口径来自 RQ 裁决，不是照抄实现）：
  A. GET /purchase/page
     A1  未登录 401（读接口同样受会话保护）
     A2  返回体键齐全（含方案A 的 maxPage）：total/page/size/pages/maxPage/list
     A3  默认 page=1/size=20，list 条数 = min(size, total)
     A4  size<1 归一为 20（防御性归一，不报错、更不允许全量）
     A5  page<1 归一为 1
     A6  size>200 钳到 200（防绕过分页拉全量）
     A7  相邻页无交集（先筛后分页不能跨页重复）
     A8  越界页 → list 空、total 不变（不报错、不返回末页数据）
     A9  同一筛选条件逐页取完 = 命中总数，且无重复无遗漏（countQuery/pageQuery 同 where）
     A10 排序稳定：id 降序（最新在前）
     A11 保留端点 /purchase/list 仍返回全量（≥ total）
     A12 非数值 size 被拒绝（不静默当默认值）
     A13 深度上限内边界允许：page=500,size=20 → 200 且 maxPage=500；size=200,page=50 → 200 且 maxPage=50
     A14 超限拒绝：page=501,size=20 → 400 + 明确文案（含「第 500 页」「10000」）；size=200,page=51 → 400（50 页）
         A14c page=Integer.MAX_VALUE 不被 int 溢出绕过 → 400（非 500/200）
     A15 归一化先于上限判断：size=99999 先钳到 200，page=1 允许且 maxPage=50
  B. GET /audit/list
     B0  未登录不返回业务成功
     B1  admin 可访问，返回数组
     B2  startTime 格式非法 → 400 + "开始日期格式应为 yyyy-MM-dd"
     B3  endTime 格式非法 → 400 + "结束日期格式应为 yyyy-MM-dd"
     B4  同一天 start=end=D → 命中 D 00:00:00 与 D 23:59:59（含头含尾）
     B5  只传 startTime=D → 含 D 当天全部（无上界）
     B6  只传 endTime=D → 含 D 00:00:00（下界开口）
     B7  窗口外记录不返回（D-1 23:59:59 / D+1 00:00:00）
     B8  operator 与时间范围叠加生效（AND，非覆盖）
     B9  返回按 id 降序

设计原则：断言以接口返回 + DB 造数为准，跑完自清（订单按 RQTAG 前缀、审计按专用 operator）。
"""
import sys
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timedelta

import pymysql

BASE = 'http://localhost:8084'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
ORDER_TAG = 'RQTAG'
AUD_TAG = 'rq06-verify'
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


def ex(sql, args=None):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.rowcount
    finally:
        conn.close()


class Sess:
    """带 cookie 的极简 HTTP 会话（同 verify_bug121 口径）"""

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
            resp = self.opener.open(req, timeout=20)
            return resp.getcode(), _parse(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, _parse(e.read())
        except Exception as e:  # noqa: BLE001
            return 0, {'code': -1, 'msg': str(e)}

    def get(self, p):
        return self.call('GET', p)

    def post(self, p, b=None):
        return self.call('POST', p, b)


def _parse(raw):
    try:
        import json as _json
        return _json.loads(raw.decode('utf-8'))
    except Exception:  # noqa: BLE001
        return {'code': -2, 'msg': raw[:120]}


# ---------------- 造数 ----------------
TS = datetime.now().strftime('%H%M%S')
ORDER_NOS = []


def seed_orders():
    """3 条带唯一标签的采购单（2 条待确认 + 1 条已确认），供筛选/分页断言"""
    sup = q('select id from supplier where deleted=0 order by id limit 1')[0]['id']
    wh = q('select id from warehouse order by id limit 1')[0]['id']
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    for i, st in enumerate([0, 0, 1], start=1):
        no = '%s-%s-%d' % (ORDER_TAG, TS, i)
        ex('insert into purchase_order(order_no,supplier_id,warehouse_id,total_amount,currency,'
           'order_status,order_time,remark,payment_status,create_time,update_time) '
           'values(%s,%s,%s,0,%s,%s,%s,%s,0,%s,%s)',
           (no, sup, wh, 'CNY', st, now, ORDER_TAG + ' 分页契约种子', now, now))
        ORDER_NOS.append(no)


def seed_audits():
    """5 条审计：D 的头/中/尾 + D-1 尾 + D+1 头，用于含头含尾判定"""
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    points = {
        'd_begin': today,
        'd_mid': today + timedelta(hours=12),
        'd_end': today.replace(hour=23, minute=59, second=59),
        'prev_end': today - timedelta(seconds=1),
        'next_begin': today + timedelta(days=1),
    }
    for k, t in points.items():
        ex('insert into sys_audit_log(operator,endpoint,http_method,params_digest,result_code,create_time) '
           'values(%s,%s,%s,%s,%s,%s)',
           (AUD_TAG, '/verify/rq06/' + k, 'GET', '-', 200, t.strftime('%Y-%m-%d %H:%M:%S')))
    return points


def cleanup():
    ex("delete from sys_audit_log where operator=%s", (AUD_TAG,))
    ex("delete from purchase_order where order_no like %s", (ORDER_TAG + '-%',))


def main():
    print('=' * 64)
    print('RQ-04 A / RQ-06① 接口契约复验')
    print('=' * 64)

    anon = Sess()
    s = Sess()

    # ---------- A. /purchase/page ----------
    print('\n[A] RQ-04 A 服务端分页')
    st, body = anon.get('/purchase/page')
    check('A1 未登录 /purchase/page 401', st == 401 and body.get('code') == 401,
          'http=%s code=%s' % (st, body.get('code')))

    st, body = s.post('/api/login', {'username': 'admin', 'password': _ADMIN})
    logged = st == 200 and body.get('code') == 200
    check('A0 admin 登录成功（后续断言前提）', logged, 'http=%s code=%s' % (st, body.get('code')))
    if not logged:
        raise SystemExit('登录失败，终止')

    st, body = s.get('/purchase/page')
    d = body.get('data') or {}
    check('A2 返回体键齐全', st == 200 and body.get('code') == 200
          and all(k in d for k in ('total', 'page', 'size', 'pages', 'maxPage', 'list')),
          'keys=%s' % sorted(d.keys()))

    total, size0, list0 = d.get('total'), d.get('size'), d.get('list') or []
    check('A3 默认 page=1/size=20 且条数=min(size,total)',
          d.get('page') == 1 and size0 == 20 and len(list0) == min(20, total),
          'page=%s size=%s len=%s total=%s' % (d.get('page'), size0, len(list0), total))

    st, b2 = s.get('/purchase/page?size=0')
    check('A4 size<1 归一为 20（不报错也不全量）',
          b2.get('code') == 200 and b2['data']['size'] == 20 and len(b2['data']['list']) <= 20,
          'size=%s len=%s' % (b2['data'].get('size'), len(b2['data'].get('list') or [])))

    st, b3 = s.get('/purchase/page?page=0&size=5')
    check('A5 page<1 归一为 1', b3['data'].get('page') == 1, 'page=%s' % b3['data'].get('page'))

    st, b4 = s.get('/purchase/page?size=201')
    check('A6 size>200 钳到 200', b4['data'].get('size') == 200 and len(b4['data']['list']) <= 200,
          'size=%s len=%s' % (b4['data'].get('size'), len(b4['data'].get('list') or [])))

    ids1 = {r['id'] for r in (d.get('list') or [])}
    st, b5 = s.get('/purchase/page?page=2&size=20')
    ids2 = {r['id'] for r in (b5['data'].get('list') or [])}
    check('A7 相邻页无交集', ids1 and ids2 and not (ids1 & ids2),
          'p1=%d p2=%d 交集=%d' % (len(ids1), len(ids2), len(ids1 & ids2)))

    # 越界页（下一页，未超深度上限时）→ 空列表；若总页数已到上限档，越界由 A14 覆盖
    next_page = d.get('pages', 1) + 1
    if next_page * 20 <= 10000:
        st, b6 = s.get('/purchase/page?page=%d&size=20' % next_page)
        check('A8 越界页 list 空 / total 不变',
              b6['data'].get('total') == total and (b6['data'].get('list') or []) == [],
              'total=%s len=%s' % (b6['data'].get('total'), len(b6['data'].get('list') or [])))
    else:
        print('[SKIP] A8 总页数已远超深度上限，越界语义由 A14 覆盖')

    # 先筛后分页：countQuery 与 pageQuery 必须同 where
    cnt = (s.get('/purchase/page?keyword=%s' % ORDER_TAG)[1]['data']).get('total')
    seen, pages = [], 0
    for p in (1, 2, 3, 4):
        r = s.get('/purchase/page?keyword=%s&size=1&page=%d' % (ORDER_TAG, p))[1]['data']
        pages = r.get('pages')
        seen += [x.get('orderNo') or x.get('order_no') for x in (r.get('list') or [])]
    check('A9 同条件逐页取完 = 命中数且无重复',
          cnt == 3 and pages == 3 and len(seen) == len(set(seen)) == 3,
          'total=%s pages=%s 取到=%s' % (cnt, pages, seen))

    st, b8 = s.get('/purchase/page?keyword=%s&status=1' % ORDER_TAG)
    check('A9b 筛选条件与分页同 where（status 叠加后 total=1）',
          b8['data'].get('total') == 1, 'total=%s' % b8['data'].get('total'))

    ids_all = [r['id'] for r in (d.get('list') or [])]
    check('A10 排序稳定 id 降序', ids_all == sorted(ids_all, reverse=True), 'head=%s' % ids_all[:3])

    st, b9 = s.get('/purchase/list')
    full = b9.get('data') or []
    check('A11 /purchase/list 仍全量（未被分页影响）',
          b9.get('code') == 200 and len(full) >= total, 'len=%s total=%s' % (len(full), total))

    st, b10 = s.get('/purchase/page?size=abc')
    check('A12 非数值 size 被拒绝（400，不静默降级为默认值）',
          b10.get('code') == 400, 'http=%s code=%s' % (st, b10.get('code')))

    # ---- 方案A（PERF-03）：分页深度上限 page*size<=10000，超限 400 ----
    st, p500 = s.get('/purchase/page?page=500&size=20')
    d500 = p500.get('data') or {}
    check('A13 上限内边界允许：page=500,size=20 → 200 且 maxPage=500',
          p500.get('code') == 200 and d500.get('page') == 500 and d500.get('maxPage') == 500,
          'code=%s page=%s maxPage=%s' % (p500.get('code'), d500.get('page'), d500.get('maxPage')))

    st, p50 = s.get('/purchase/page?page=50&size=200')
    d50 = p50.get('data') or {}
    check('A13b size=200 时边界为 50 页：page=50 → 200 且 maxPage=50',
          p50.get('code') == 200 and d50.get('maxPage') == 50,
          'code=%s maxPage=%s' % (p50.get('code'), d50.get('maxPage')))

    st, p501 = s.get('/purchase/page?page=501&size=20')
    msg501 = p501.get('msg') or ''
    check('A14 超限拒绝：page=501,size=20 → 400 + 文案（第 500 页 / 10000 / 筛查）',
          p501.get('code') == 400 and '最多可翻至第 500 页' in msg501
          and '10000' in msg501 and '筛选' in msg501,
          'code=%s msg=%s' % (p501.get('code'), msg501))

    st, p51 = s.get('/purchase/page?page=51&size=200')
    check('A14b size=200 超限（page=51）→ 400 且文案上限为 50 页',
          p51.get('code') == 400 and '最多可翻至第 50 页' in (p51.get('msg') or ''),
          'code=%s msg=%s' % (p51.get('code'), p51.get('msg')))

    st, pbig = s.get('/purchase/page?page=2147483647&size=20')
    check('A14c 极大 page 不被 int 溢出绕过 → 400（非 200/500）',
          pbig.get('code') == 400, 'code=%s msg=%s' % (pbig.get('code'), pbig.get('msg')))

    st, pnorm = s.get('/purchase/page?page=1&size=99999')
    dnorm = pnorm.get('data') or {}
    check('A15 归一化先于上限判断：size=99999→200、page=1 → 200 且 maxPage=50',
          pnorm.get('code') == 200 and dnorm.get('size') == 200 and dnorm.get('maxPage') == 50,
          'code=%s size=%s maxPage=%s' % (pnorm.get('code'), dnorm.get('size'), dnorm.get('maxPage')))

    # ---------- B. /audit/list ----------
    print('\n[B] RQ-06① 审计时间范围')
    st, body = anon.get('/audit/list')
    check('B0 未登录不返回业务成功', body.get('code') != 200, 'http=%s code=%s' % (st, body.get('code')))

    st, body = s.get('/audit/list')
    check('B1 admin 可访问且返回数组',
          st == 200 and body.get('code') == 200 and isinstance(body.get('data'), list),
          'len=%s' % (len(body.get('data') or []) if isinstance(body.get('data'), list) else 'n/a'))

    st, b11 = s.get('/audit/list?startTime=2026/11/22')
    check('B2 startTime 格式非法 → 400 + 文案',
          b11.get('code') == 400 and '开始日期格式应为 yyyy-MM-dd' in (b11.get('msg') or ''),
          'code=%s msg=%s' % (b11.get('code'), b11.get('msg')))

    st, b12 = s.get('/audit/list?endTime=20261122')
    check('B3 endTime 格式非法 → 400 + 文案',
          b12.get('code') == 400 and '结束日期格式应为 yyyy-MM-dd' in (b12.get('msg') or ''),
          'code=%s msg=%s' % (b12.get('code'), b12.get('msg')))

    points = seed_audits()
    D = points['d_begin'].strftime('%Y-%m-%d')
    D_1 = (points['d_begin'] - timedelta(days=1)).strftime('%Y-%m-%d')
    D1 = points['next_begin'].strftime('%Y-%m-%d')

    def aud(qs):
        r = s.get('/audit/list?operator=%s&%s' % (AUD_TAG, qs))[1]
        return r.get('code'), [x['endpoint'].rsplit('/', 1)[-1] for x in (r.get('data') or [])]

    c, eps = aud('startTime=%s&endTime=%s' % (D, D))
    check('B4 同一天窗口含头含尾（00:00:00 与 23:59:59 都命中）',
          c == 200 and set(eps) == {'d_begin', 'd_mid', 'd_end'},
          '命中=%s' % sorted(eps))

    c, eps = aud('startTime=%s' % D)
    check('B5 只传 startTime 无上界（含当天全部）',
          'd_begin' in eps and 'd_end' in eps and 'prev_end' not in eps,
          '命中=%s' % sorted(eps))

    c, eps = aud('endTime=%s' % D)
    check('B6 只传 endTime 下界开口（含 D 00:00:00）',
          'd_begin' in eps and 'next_begin' not in eps,
          '命中=%s' % sorted(eps))

    c, eps = aud('startTime=%s&endTime=%s' % (D_1, D1))
    check('B7 相邻日边界正确（D-1 23:59:59 命中、D+1 00:00:00 命中）',
          set(eps) == {'prev_end', 'next_begin', 'd_begin', 'd_mid', 'd_end'},
          '命中=%s' % sorted(eps))

    r_tag = s.get('/audit/list?operator=%s&startTime=%s&endTime=%s' % (AUD_TAG, D, D))[1]
    r_adm = s.get('/audit/list?operator=admin&startTime=%s&endTime=%s' % (D, D))[1]
    tag_eps = [x['endpoint'] for x in (r_tag.get('data') or [])]
    adm_eps = [x['endpoint'] for x in (r_adm.get('data') or [])]
    check('B8 operator 与时间范围叠加（AND，两份结果互不串味）',
          r_tag.get('code') == 200
          and all(e.startswith('/verify/rq06/') for e in tag_eps)
          and not any(e.startswith('/verify/rq06/') for e in adm_eps),
          'verify 组=%d 条, admin 组=%d 条' % (len(tag_eps), len(adm_eps)))

    st, b13 = s.get('/audit/list?operator=%s' % AUD_TAG)
    ids = [x['id'] for x in (b13.get('data') or [])]
    check('B9 返回按 id 降序', ids == sorted(ids, reverse=True), 'head=%s' % ids[:5])


if __name__ == '__main__':
    try:
        cleanup()
        seed_orders()
        main()
    except SystemExit:
        pass
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        RESULTS.append(('运行时异常', False, ''))
    finally:
        cleanup()
        ok = sum(1 for _, p, _ in RESULTS if p)
        print('\n' + '-' * 64)
        print('结果：%d/%d 通过' % (ok, len(RESULTS)))
        for n, p, dt in RESULTS:
            if not p:
                print('  [未通过] %s  | %s' % (n, dt))
        sys.exit(0 if ok == len(RESULTS) and RESULTS else 1)
