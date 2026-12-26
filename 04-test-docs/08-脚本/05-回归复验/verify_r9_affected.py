# -*- coding: utf-8 -*-
"""R9 轮：用例库受影响行复验（回收站恢复链 / 审计口径）

用法：
    python _自动化/05-回归复验/verify_r9_affected.py

为什么要单独跑这一遍：
    RQ-05 给回收站加了能力边界提示、RQ-06① 给审计加了时间范围过滤。
    用例库对应行（TC-F08-009/010/011/012、TC-F06-001/006）上次执行在 R8 之前，
    本轮 UI 手工走查只覆盖了「说明条/三分类/空态/软删可见/恢复」，
    「恢复后引用是否真的可用」「重复恢复是否幂等」「viewer 是否 403」没有直接证据。
    这里补上，避免台账把"没验"写成"通过"。

覆盖：
  A1 TC-F08-009 恢复供应商后引用恢复（deleted=0 且能挂商品）
  A2 TC-F08-010 恢复商品闭环（deleted=0 且列表可见）
  A3 TC-F08-011 重复恢复幂等（第二次 404，状态不反复）
  A4 TC-F08-012 回收站操作权限（viewer 403）
  A5 TC-F06-001 写操作记一条审计（+1 且末条 endpoint 对）
  A6 TC-F06-006 登录/登出不记写审计（login/logout 类审计恒为 0）

设计：造数打 R9TAG 标记；结束时物理删除造的商品与供应商。
"""
import sys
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
TAG = 'R9TAG'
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


def _parse(raw):
    try:
        import json as _json
        return _json.loads(raw.decode('utf-8'))
    except Exception:  # noqa: BLE001
        return {'code': -2, 'msg': raw[:120]}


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


def cleanup():
    """物理删除本轮造数（先删商品再删供应商，避免残留指向）"""
    ex("delete from goods where goods_no like %s", (TAG + '%',))
    ex("delete from supplier where supplier_name like %s", (TAG + '%',))


def main():
    tag = TAG + '-' + datetime.now().strftime('%H%M%S')

    # ---------- A6 前置：登录类审计基线 ----------
    login_audit_before = q1("select count(*) c from sys_audit_log "
                            "where endpoint like '%%login%%' or endpoint like '%%logout%%'")['c']

    admin = Sess()
    st, body = admin.post('/api/login', {'username': 'admin', 'password': _ADMIN})
    if body.get('code') != 200:
        raise SystemExit('admin 登录失败，终止')

    # ---------- 造供应商 ----------
    st, body = admin.post('/supplier/add', {
        'supplierName': tag + ' 临时供应商', 'contactPerson': '张三',
        'phone': '13800000000', 'address': '测试地址', 'businessScope': '测试', 'status': 1})
    if body.get('code') != 200:
        raise SystemExit('造供应商失败：%s' % body.get('msg'))
    sup = q1("select id from supplier where supplier_name=%s", (tag + ' 临时供应商',))
    sid = sup['id']

    # 软删（模拟后台删除，恢复动作走接口）
    ex("update supplier set deleted=1 where id=%s", (sid,))

    # ---------- A1 恢复供应商后引用恢复 ----------
    st, body = admin.post('/recycle/supplier/%d/restore' % sid)
    sup_after = q1("select deleted from supplier where id=%s", (sid,))['deleted']
    # 注意：goods.standard_temp 是 NOT NULL 且无默认值，不传会撞约束被判 409
    st2, body2 = admin.post('/goods/add', {
        'goodsNo': tag + '-G1', 'goodsName': tag + ' 引用商品', 'goodsCategory': '测试',
        'supplierId': sid, 'unit': '箱', 'price': 1, 'stock': 0,
        'standardTemp': 5, 'standardHumidity': 85, 'shelfLife': 30, 'status': 1})
    check('A1 TC-F08-009 恢复供应商后 deleted=0 且能挂商品（引用恢复）',
          st == 200 and body.get('code') == 200 and sup_after == 0 and body2.get('code') == 200,
          'restore=%s deleted=%s 建商品=%s' % (body.get('msg'), sup_after, body2.get('msg')))
    gid = q1("select id from goods where goods_no=%s", (tag + '-G1',))['id']

    # ---------- A2 恢复商品闭环 ----------
    ex("update goods set deleted=1 where id=%s", (gid,))
    st, body = admin.post('/recycle/goods/%d/restore' % gid)
    g_after = q1("select deleted from goods where id=%s", (gid,))['deleted']
    st2, lst = admin.get('/goods/list')
    names = [str(x.get('goodsName') or x.get('goods_name') or '') for x in (lst.get('data') or [])]
    visible = any(tag + ' 引用商品' in n for n in names)
    check('A2 TC-F08-010 恢复商品后 deleted=0 且列表可见（闭环）',
          body.get('code') == 200 and g_after == 0 and visible,
          'restore=%s deleted=%s 列表可见=%s' % (body.get('msg'), g_after, visible))

    # ---------- A3 重复恢复幂等 ----------
    st, body = admin.post('/recycle/goods/%d/restore' % gid)
    g_after2 = q1("select deleted from goods where id=%s", (gid,))['deleted']
    check('A3 TC-F08-011 重复恢复幂等（第二次 404，deleted 稳定为 0）',
          body.get('code') == 404 and g_after2 == 0,
          'code=%s msg=%s deleted=%s' % (body.get('code'), body.get('msg'), g_after2))

    # ---------- A4 viewer 恢复被拒 ----------
    viewer = Sess()
    st, body = viewer.post('/api/login', {'username': 'viewer1', 'password': _ADMIN})
    v_login = body.get('code')
    st, body = viewer.post('/recycle/goods/%d/restore' % gid)
    check('A4 TC-F08-012 回收站恢复对 viewer 拒绝（403）',
          v_login == 200 and body.get('code') == 403,
          'viewer登录=%s restore code=%s msg=%s' % (v_login, body.get('code'), body.get('msg')))

    # ---------- A5 写操作记一条审计 ----------
    # 基线必须紧贴被测写操作取：本脚本前面已经产生 supplier/add、restore、goods/add 等多条审计，
    # 用脚本开头的计数会得到 +6，误判成"一次写操作记多条"
    audit_before = q1('select count(*) c from sys_audit_log')['c']
    st, body = admin.post('/goods/add', {
        'goodsNo': tag + '-G2', 'goodsName': tag + ' 审计探针', 'goodsCategory': '测试',
        'supplierId': sid, 'unit': '箱', 'price': 1, 'stock': 0,
        'standardTemp': 5, 'standardHumidity': 85, 'shelfLife': 30, 'status': 1})
    audit_after = q1('select count(*) c from sys_audit_log')['c']
    last = q1('select endpoint, operator from sys_audit_log order by id desc limit 1')
    check('A5 TC-F06-001 写操作记一条审计（+1 且末条 endpoint=/goods/add）',
          body.get('code') == 200 and audit_after == audit_before + 1
          and str(last.get('endpoint')) == '/goods/add',
          '审计 %s→%s 末条=%s' % (audit_before, audit_after, last.get('endpoint')))

    # ---------- A6 登录/登出不记写审计 ----------
    login_audit_after = q1("select count(*) c from sys_audit_log "
                           "where endpoint like '%%login%%' or endpoint like '%%logout%%'")['c']
    check('A6 TC-F06-006 登录/登出不记写审计（login/logout 类审计恒为 0）',
          login_audit_before == 0 and login_audit_after == 0,
          '登录前=%s 登录后=%s（本轮登录 2 次）' % (login_audit_before, login_audit_after))

    # ---------- 清理 ----------
    cleanup()
    left_g = q1("select count(*) c from goods where goods_no like %s", (TAG + '%',))['c']
    left_s = q1("select count(*) c from supplier where supplier_name like %s", (TAG + '%',))['c']
    check('清理造数（商品/供应商均无残留）', left_g == 0 and left_s == 0,
          '商品残留=%s 供应商残留=%s' % (left_g, left_s))

    ok = sum(1 for _, c, _ in RESULTS if c)
    print('\n结果: %d/%d 通过' % (ok, len(RESULTS)))
    return 0 if ok == len(RESULTS) else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        cleanup()
        sys.exit(2)
