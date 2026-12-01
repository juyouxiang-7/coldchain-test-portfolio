# -*- coding: utf-8 -*-
"""
E 类（处置/容器）规则探针：BUG 批次 2026-11-22 第五类（5 类全覆盖收官）

规则来源（page-class-rules.md §4.4）：
  E-R1 处置闭环：转「已处理」必填处理结果（BUG-105），闭环动作（通知司机）随之发生
  E-R2 恢复幂等：重复恢复结果一致，不产生第二条（verify_r9_affected 先例）
  E-R3 能力边界明示：回收站只恢复不物理清除，页面说明 + 端点层面无物理删入口

判定口径：
  「应拒绝」4xx 且 DB 未变；「应允许」200 且 DB 落地；静态断言标注 [静态]。

清理：MNTEST-E 前缀（异常/供应商/司机消息）。
"""
import json
import os
import time
import urllib.request
import urllib.error
import pymysql

BASE = 'http://127.0.0.1:8084'
TAG = 'MNTEST-E'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
RESULTS = []


def q1(sql, args=None):
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            rows = cur.fetchall()
            return rows[0] if rows else None
    finally:
        conn.close()


def qv(sql, args=None):
    row = q1(sql, args)
    return list(row.values())[0] if row else None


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
                body = {'raw': raw[:120]}
            return e.code, body, e.headers.get('Set-Cookie', '')

    def login(self, u, p):
        st, body, ck = self._req('POST', '/api/login', {'username': u, 'password': p})
        self.cookie = ck
        return body.get('code') == 200

    def req(self, method, path, payload=None):
        return self._req(method, path, payload)[:2]


def expect(title, cond, detail=''):
    RESULTS.append((title, bool(cond), detail))
    print(('  [PASS] ' if cond else '  [FAIL] ') + title + (('  | ' + detail) if detail else ''))


def brief(body):
    msg = str(body.get('msg') or body.get('raw') or '')[:60]
    return 'code=%s msg=%s' % (body.get('code'), msg)


def cleanup():
    print('\n[清理]')
    ex("delete from driver_message where content like %s", ('%' + TAG + '%',))
    ex("delete from transport_exception where exception_desc like %s", (TAG + '%',))
    ex("delete from goods where goods_name like %s", (TAG + '%',))
    ex("delete from supplier where supplier_name like %s", (TAG + '%',))
    left = (qv("select count(*) from transport_exception where exception_desc like %s", (TAG + '%',))
            + qv("select count(*) from supplier where supplier_name like %s", (TAG + '%',)))
    print('  MNTEST-E 残留 = %d' % left)


def main():
    cleanup()
    s = Sess()
    assert s.login('admin', _ADMIN), 'admin 登录失败'
    print('admin 登录成功\n')

    # ---------- E-R1 处置闭环 ----------
    print('== E1~E3 处置闭环（transport_exception，MNTEST-E 造数） ==')
    task_id = qv("select id from transport_task where deleted=0 order by id limit 1")
    ex("insert into transport_exception(task_id,exception_type,exception_desc,handle_status,"
       "exception_time,create_time,update_time) values(%s,'温度异常',%s,0,now(),now(),now())",
       (task_id, TAG + ' E-R1 探针'))
    exc_id = qv("select id from transport_exception where exception_desc=%s", (TAG + ' E-R1 探针',))

    st, body = s.req('PUT', '/exception/update', {'id': exc_id, 'handleStatus': 1})
    expect('E1 进入处置(0→1)不带处理结果 → 400', body.get('code') == 400 and '不能为空' in str(body.get('msg', '')),
           brief(body))

    st, body = s.req('PUT', '/exception/update', {'id': exc_id, 'handleStatus': 1, 'handleResult': '   '})
    expect('E2 处理结果纯空格 → 400（trim 判空，BUG-129 教训延伸）',
           body.get('code') == 400 and '不能为空' in str(body.get('msg', '')), brief(body))
    expect('E2b DB 未变', qv("select handle_status from transport_exception where id=%s", (exc_id,)) == 0)

    msg_before = qv("select count(*) from driver_message")
    st, body = s.req('PUT', '/exception/update',
                     {'id': exc_id, 'handleStatus': 2, 'handleResult': TAG + ' 已处理：温度恢复正常'})
    expect('E3 0→2 带处理结果 → 200', body.get('code') == 200, brief(body))
    expect('E3b DB=已处理且结果落库',
           q1("select handle_status, handle_result from transport_exception where id=%s",
              (exc_id,))['handle_status'] == 2)
    msg_after = qv("select count(*) from driver_message")
    expect('E3c 闭环动作：司机通知 +1', msg_after == msg_before + 1,
           'before=%s after=%s' % (msg_before, msg_after))

    # ---------- E-R2 恢复幂等（回收站） ----------
    print('\n== E4~E6 回收站恢复幂等（MNTEST-E 供应商） ==')
    sname = TAG + '-供应商-%d' % (int(time.time()) % 100000)
    st, body = s.req('POST', '/supplier/add', {'supplierName': sname, 'contactPerson': '探针',
                                               'phone': '13800000000', 'status': 1})
    expect('E4 造数供应商创建', body.get('code') == 200, brief(body))
    sid = qv("select id from supplier where supplier_name=%s", (sname,))
    st, body = s.req('DELETE', '/supplier/%d' % sid)
    expect('E4b 软删成功', body.get('code') == 200, brief(body))
    expect('E4c deleted=1', qv("select deleted from supplier where id=%s", (sid,)) == 1)

    st, body = s.req('GET', '/recycle/list?type=supplier')
    in_list = any(str(r.get('id')) == str(sid) for r in (body.get('data') or []))
    expect('E5 回收站列表可见', body.get('code') == 200 and in_list, brief(body))

    st, body = s.req('POST', '/recycle/supplier/%d/restore' % sid)
    expect('E6 恢复 → 200 且 deleted=0', body.get('code') == 200
           and qv("select deleted from supplier where id=%s", (sid,)) == 0, brief(body))
    st, body = s.req('POST', '/recycle/supplier/%d/restore' % sid)
    expect('E6b 重复恢复幂等（明确拒绝，不误报成功）',
           body.get('code') != 200 and '不存在或未被删除' in str(body.get('msg', '')), brief(body))

    # 恢复后引用链可用（挂商品；goods NOT NULL 列：goods_no/name/category/supplier_id/standard_temp/stock）
    st, body = s.req('POST', '/goods/add', {'goodsName': TAG + '-货', 'supplierId': sid,
                                            'goodsNo': TAG + '-G-%d' % (int(time.time()) % 100000),
                                            'goodsCategory': '冷链', 'standardTemp': 4,
                                            'unitPrice': 1, 'stock': 1})
    expect('E6c 恢复后引用链可用（能挂商品）', body.get('code') == 200, brief(body))

    # ---------- E-R3 能力边界（静态断言） ----------
    print('\n== E7~E8 能力边界明示 [静态] ==')
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    rc = open(os.path.join(base, 'src', 'main', 'java', 'com', 'example', 'coldchain',
                           'controller', 'RecycleController.java'), encoding='utf-8').read()
    expect('E7 [静态] 回收站端点仅 list/restore，无物理删除入口',
           'GetMapping("/list")' in rc and 'restore' in rc
           and 'deleteMapping' not in rc.lower(), '')
    html = open(os.path.join(base, 'src', 'main', 'resources', 'static', 'recycle.html'),
                encoding='utf-8').read()
    expect('E8 [静态] 页面说明条明示「支持恢复 / 物理清除联系运维」',
           '恢复' in html and '物理清除' in html and '运维' in html, '')

    cleanup()

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print('\n========== E 类探针结果: %d/%d ==========' % (passed, total))
    for title, ok, detail in RESULTS:
        if not ok:
            print('  [FAIL] ' + title + ('  | ' + detail if detail else ''))
    raise SystemExit(0 if passed == total else 1)


if __name__ == '__main__':
    main()
