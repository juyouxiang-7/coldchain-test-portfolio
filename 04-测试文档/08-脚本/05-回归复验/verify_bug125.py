# -*- coding: utf-8 -*-
"""BUG-125 修复复验：删除被采购明细引用的商品必须被拦截（软删表补引用校验）

用法：
    python _自动化/05-回归复验/verify_bug125.py

背景：
    goods 走软删（update deleted=1），不像仓库/路线/节点/司机那样有 DB 外键兜底，
    删除前也没做业务层校验 → 删了照样返回"删除成功"，商品从列表消失但采购明细
    仍指向它（2026-11-22 接口回归 REL-012 抓到，实测 18 行明细引用 goods id=1）。

覆盖场景：
  V1 删除有引用的商品 → 400，文案含引用条数，DB 仍 deleted=0（不是静默成功）
  V2 文案里的条数与 DB 实际引用数一致（不能写死 N，否则数字骗人）
  V3 删除无引用的商品 → 200 删除成功，DB deleted=1（正常路径不能被拦死）
  V4 恢复现场（V3 造的临时商品物理删除）

设计原则：DB 为准；造数与清理配套；跑完不留痕。
"""
import sys
import traceback
import urllib.error
import urllib.request
from datetime import datetime

import pymysql

BASE = 'http://localhost:8084'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
TAG = 'BUG125-TMP'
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

    def get(self, p):
        return self.call('GET', p)

    def post(self, p, b=None):
        return self.call('POST', p, b)

    def delete(self, p):
        return self.call('DELETE', p)


def _parse(raw):
    try:
        import json as _json
        return _json.loads(raw.decode('utf-8'))
    except Exception:  # noqa: BLE001
        return {'code': -2, 'msg': raw[:120]}


def main():
    print('=' * 60)
    print('BUG-125 复验：商品删除引用校验')
    print('=' * 60)

    s = Sess()
    st, body = s.post('/api/login', {'username': 'admin', 'password': _ADMIN})
    if body.get('code') != 200:
        raise SystemExit('登录失败，终止')

    # 找一个"有引用"的商品（按 DB 实查，不写死 id）
    ref = q1('select goods_id, count(*) c from purchase_order_item '
             'group by goods_id order by c desc limit 1')
    if not ref:
        raise SystemExit('DB 无采购明细，无法构造引用场景')
    goods_id, expect_ref = ref['goods_id'], ref['c']
    goods = q1('select id, goods_name, deleted from goods where id=%s', (goods_id,))
    # 现场校正：接口回归跑完可能留下 deleted=1（REL-012 每次都点删除），先复位再验，
    # 否则 V1 的"未被软删"会误判
    if goods['deleted'] != 0:
        ex('update goods set deleted=0 where id=%s', (goods_id,))
        print('[现场校正] goods id=%s 原 deleted=1，已复位为 0' % goods_id)
    print('\n目标商品：id=%s %s，DB 引用 %d 条' % (goods_id, goods['goods_name'], expect_ref))

    # V1 删除有引用商品 → 400，且 DB 不能被改
    st, body = s.delete('/goods/%d' % goods_id)
    msg = str(body.get('msg') or '')
    after = q1('select deleted from goods where id=%s', (goods_id,))['deleted']
    check('V1 删除被引用商品被拦截（400 且未软删）',
          body.get('code') == 400 and after == 0,
          'code=%s deleted=%s msg=%s' % (body.get('code'), after, msg))

    # V2 文案里的条数与 DB 一致
    check('V2 拦截文案的引用条数与 DB 一致',
          ('【%d】' % expect_ref) in msg, 'msg=%s（DB=%d）' % (msg, expect_ref))

    # V3 无引用商品可正常删除（不能一刀切拦死）
    no = TAG + '-' + datetime.now().strftime('%H%M%S')
    sup = q1('select id from supplier where deleted=0 order by id limit 1')['id']
    ex('insert into goods(goods_no,goods_name,goods_category,supplier_id,standard_temp,'
       'unit,price,stock,status,deleted,create_time) '
       'values(%s,%s,%s,%s,0,%s,1,0,1,0,now())',
       (no, TAG + ' 临时商品', '测试', sup, '箱'))
    tmp_id = q1('select id from goods where goods_no=%s', (no,))['id']
    refs = q1('select count(*) c from purchase_order_item where goods_id=%s', (tmp_id,))['c']
    st, body = s.delete('/goods/%d' % tmp_id)
    after = q1('select deleted from goods where id=%s', (tmp_id,))['deleted']
    check('V3 无引用商品正常删除（200 + deleted=1）',
          refs == 0 and body.get('code') == 200 and after == 1,
          'refs=%d code=%s deleted=%s' % (refs, body.get('code'), after))


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        pass
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        RESULTS.append(('运行时异常', False, ''))
    finally:
        # V4 清理临时商品（物理删，不留痕）
        try:
            ex('delete from goods where goods_no like %s', (TAG + '%',))
            print('\n[清理] 临时商品已物理删除')
        except Exception as e:  # noqa: BLE001
            print('[清理失败]', e)
        ok = sum(1 for _, p, _ in RESULTS if p)
        print('-' * 60)
        print('结果：%d/%d 通过' % (ok, len(RESULTS)))
        for n, p, dt in RESULTS:
            if not p:
                print('  [未通过] %s | %s' % (n, dt))
        sys.exit(0 if ok == len(RESULTS) and RESULTS else 1)
