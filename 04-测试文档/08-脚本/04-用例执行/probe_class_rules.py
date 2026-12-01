# -*- coding: utf-8 -*-
"""
同类实体规则一致性探针（只读判断 + 造数即清）

目的：验证"白盒按类对齐"能否检出黑盒难发现的问题。
对照组 supplier（规则齐）vs 实验组 warehouse / route / node（同类但规则缺）。

结论口径：
  - 主数据实体都有「名称/编码唯一」这条规则（supplier BUG-41 确立）
  - 缺这条规则的实体 = 同类不同规 = 缺陷候选
"""
import json
import time
import urllib.request
import urllib.error
import pymysql

BASE = 'http://127.0.0.1:8084'
TAG = 'MNTEST-RULE'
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
            return resp.status, json.loads(raw) if raw else {}, resp.headers.get('Set-Cookie', '')
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                body = json.loads(raw)
            except Exception:
                body = {'raw': raw[:120]}
            return e.code, body, e.headers.get('Set-Cookie', '')

    def post(self, p, d):
        return self._req('POST', p, d)[:2]

    def delete(self, p):
        return self._req('DELETE', p)[:2]


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(('  [PASS] ' if cond else '  [FAIL] ') + name + (('  | ' + detail) if detail else ''))


def note(name, detail):
    RESULTS.append((name, None, detail))
    print('  [NOTE] ' + name + '  | ' + detail)


def cleanup():
    # 顺序敏感：purchase_order 引用 warehouse（DB 外键），必须先删子表
    ex("delete from purchase_order_item where order_no like %s", (TAG + '%',))
    ex("delete from purchase_order where order_no like %s or remark like %s",
       (TAG + '%', TAG + '%'))
    ex("delete from warehouse where warehouse_name like %s", (TAG + '%',))
    ex("delete from logistics_node where node_code like %s or node_name like %s",
       (TAG + '%', TAG + '%'))
    ex("delete from transport_route where route_name like %s", (TAG + '%',))
    ex("delete from supplier where supplier_name like %s", (TAG + '%',))
    # 空名探针残留（NOT NULL 只拦 null，空串能过）
    ex("delete from warehouse where warehouse_name='' or warehouse_name is null")
    ex("delete from supplier where trim(supplier_name)=''")
    ex("delete from logistics_node where node_name='' or node_name is null "
       "or node_code='' or node_code is null")
    ex("delete from vehicle where trim(plate_no)=''")
    ex("delete from goods where trim(goods_no)=''")


def main():
    cleanup()
    s = Sess()
    if not s.login('admin', _ADMIN):
        print('登录失败，终止')
        return 1
    print('admin 登录成功\n')

    ts = str(int(time.time()))[-6:]

    # ================= A. 对照组：supplier 重名应被拒 =================
    print('=== A. 对照组 supplier（BUG-41 已确立唯一规则）===')
    name = '%s-对照-%s' % (TAG, ts)
    st, body = s.post('/supplier/add', {'supplierName': name, 'contactPerson': '张三',
                                        'phone': '13800000000', 'address': '测试',
                                        'businessScope': '测试', 'status': 1})
    first_ok = body.get('code') == 200
    st2, body2 = s.post('/supplier/add', {'supplierName': name, 'contactPerson': '李四',
                                          'phone': '13800000001', 'address': '测试',
                                          'businessScope': '测试', 'status': 1})
    check('A1 supplier 首次新增成功（造数基线）', first_ok, 'code=%s' % body.get('code'))
    check('A2 supplier 重名被拒（规则有效，作为对照）',
          body2.get('code') != 200 and '已存在' in str(body2.get('msg', '')),
          'code=%s msg=%s' % (body2.get('code'), body2.get('msg')))
    dup_sup = q1("select count(*) c from supplier where supplier_name=%s", (name,))['c']
    check('A3 supplier 重名未落库（DB 只有 1 条）', dup_sup == 1, 'DB=%d 条' % dup_sup)

    # ================= B. 实验组：warehouse 重名 =================
    print('\n=== B. warehouse（getByName 已定义但 add 未调用）===')
    wname = '%s-仓-%s' % (TAG, ts)
    st, body = s.post('/warehouse/add', {'warehouseName': wname, 'address': '测试地址',
                                         'contactPerson': '张三', 'phone': '13800000000',
                                         'capacity': 100, 'status': 1})
    ok1 = body.get('code') == 200
    st2, body2 = s.post('/warehouse/add', {'warehouseName': wname, 'address': '测试地址2',
                                           'contactPerson': '李四', 'phone': '13800000001',
                                           'capacity': 200, 'status': 1})
    ok2 = body2.get('code') == 200
    cnt = q1("select count(*) c from warehouse where warehouse_name=%s", (wname,))['c']
    check('B1 warehouse 同名应被拒（与 A2 同一口径）',
          (not ok2) and '已存在' in str(body2.get('msg', '')) and cnt == 1,
          '第二次 code=%s msg=%s，DB 落 %d 条' % (body2.get('code'), body2.get('msg'), cnt))

    # ================= C. 实验组：node 重复 nodeCode =================
    print('\n=== C. logistics_node（getByNodeCode 已定义但 add 未调用）===')
    ncode = '%s-C-%s' % (TAG, ts)
    st, body = s.post('/logisticsNode/add', {'nodeCode': ncode, 'nodeName': TAG + '-节点1',
                                             'nodeType': '中转站', 'address': '测试',
                                             'contactPerson': '张三', 'phone': '13800000000',
                                             'status': 1})
    st2, body2 = s.post('/logisticsNode/add', {'nodeCode': ncode, 'nodeName': TAG + '-节点2',
                                               'nodeType': '中转站', 'address': '测试',
                                               'contactPerson': '李四', 'phone': '13800000001',
                                               'status': 1})
    ncnt = q1("select count(*) c from logistics_node where node_code=%s", (ncode,))['c']
    check('C1 logistics_node 同编码应被拒',
          body2.get('code') != 200 and '已存在' in str(body2.get('msg', '')) and ncnt == 1,
          '第二次 code=%s msg=%s，DB 落 %d 条' % (body2.get('code'), body2.get('msg'), ncnt))

    # ================= D. 实验组：route 重名 =================
    print('\n=== D. transport_route（无唯一规则、无唯一索引）===')
    rname = '%s-线-%s' % (TAG, ts)
    w1 = q1("select id from warehouse where warehouse_name=%s limit 1", (wname,))
    w2 = q1("select min(id) i from warehouse")['i']
    payload = {'routeName': rname, 'startWarehouseId': w2, 'endWarehouseId': w2,
               'startPoint': 'A', 'endPoint': 'B', 'routeDistance': 100,
               'expectedDuration': 60, 'routeStatus': 1}
    st, body = s.post('/route/add', payload)
    st2, body2 = s.post('/route/add', payload)
    rcnt = q1("select count(*) c from transport_route where route_name=%s", (rname,))['c']
    check('D1 transport_route 同名应被拒',
          body2.get('code') != 200 and '已存在' in str(body2.get('msg', '')) and rcnt == 1,
          '第一次=%s 第二次=%s msg=%s，DB 落 %d 条'
          % (body.get('code'), body2.get('code'), body2.get('msg'), rcnt))

    # ================= E. 删不存在记录返回 500？ =================
    print('\n=== E. 删除不存在的记录（16 个页面同一模式）===')
    for ep, label in [('/supplier/99999999', 'supplier'),
                      ('/warehouse/99999999', 'warehouse'),
                      ('/logisticsNode/99999999', 'logistics_node')]:
        st, body = s.delete(ep)
        check('E %s 删不存在 id 应 4xx 而非 500' % label,
              body.get('code') not in (200, 500) or st != 200,
              'http=%s code=%s msg=%s' % (st, body.get('code'), body.get('msg')))

    # ================= F. 删被引用 warehouse 的文案 =================
    print('\n=== F. 删被引用父记录的提示口径 ===')
    wid = q1("select id from warehouse where warehouse_name=%s limit 1", (wname,))
    if wid:
        ex("insert into purchase_order(order_no,supplier_id,warehouse_id,total_amount,currency,"
           "order_status,order_time,remark,payment_status,create_time,update_time) "
           "values(%s,1,%s,0,'CNY',0,now(),%s,0,now(),now())",
           ('%s-PO-%s' % (TAG, ts), wid['id'], TAG + ' 引用探针'))
        st, body = s.delete('/warehouse/%s' % wid['id'])
        msg = str(body.get('msg', ''))
        check('F1 warehouse 被引用时拦截（安全）', body.get('code') != 200,
              'code=%s msg=%s' % (body.get('code'), msg[:70]))
        note('F2 拦截文案是否说明"被什么引用、多少条"',
             '对比：supplier/goods 说「被【N】张采购订单引用」；本处：%s' % (msg[:70] or '（无文案）'))

    # ================= G. 必填缺失：空串 / 纯空格 =================
    print('\n=== G. 名称必填（服务端校验，NOT NULL 拦不住空串）===')
    base_wh = q1("select coalesce(max(id),0) m from warehouse")['m']
    base_sp = q1("select coalesce(max(id),0) m from supplier")['m']
    base_nd = q1("select coalesce(max(id),0) m from logistics_node")['m']

    st, body = s.post('/warehouse/add', {'warehouseName': '', 'address': '空名探针',
                                         'contactPerson': 'x', 'phone': '1',
                                         'capacity': 1, 'status': 1})
    c = q1("select count(*) c from warehouse where id>%s and (warehouse_name='' "
           "or warehouse_name is null)", (base_wh,))['c']
    check('G1 warehouse 空名称应被拒', body.get('code') != 200 and c == 0,
          'code=%s msg=%s DB空名=%d' % (body.get('code'), str(body.get('msg'))[:36], c))

    st, body = s.post('/supplier/add', {'supplierName': '   ', 'contactPerson': 'x',
                                        'phone': '1', 'address': 'x',
                                        'businessScope': 'x', 'status': 1})
    c = q1("select count(*) c from supplier where id>%s and trim(supplier_name)=''",
           (base_sp,))['c']
    check('G2 supplier 纯空格名称应被拒', body.get('code') != 200 and c == 0,
          'code=%s msg=%s DB纯空格=%d' % (body.get('code'), str(body.get('msg'))[:36], c))

    st, body = s.post('/logisticsNode/add', {'nodeCode': '', 'nodeName': '',
                                             'nodeType': '中转站', 'address': 'x',
                                             'contactPerson': 'x', 'phone': '1', 'status': 1})
    c = q1("select count(*) c from logistics_node where id>%s and (node_name='' "
           "or node_name is null or node_code='' or node_code is null)", (base_nd,))['c']
    check('G3 logistics_node 空名称/编码应被拒', body.get('code') != 200 and c == 0,
          'code=%s msg=%s DB空名=%d' % (body.get('code'), str(body.get('msg'))[:36], c))

    # G4/G5：纯空格（前端 !form.x 判定为 truthy，拦不住 —— 用户可达路径）
    base_vh = q1("select coalesce(max(id),0) m from vehicle")['m']
    base_gd = q1("select coalesce(max(id),0) m from goods")['m']
    st, body = s.post('/vehicle/add', {'plateNo': '   ', 'vehicleType': '冷藏车',
                                       'vehicleStatus': 0})
    c = q1("select count(*) c from vehicle where id>%s and trim(plate_no)=''", (base_vh,))['c']
    check('G4 vehicle 纯空格车牌应被拒（前端 !plateNo 拦不住空格）',
          body.get('code') != 200 and c == 0,
          'code=%s msg=%s DB空白车牌=%d' % (body.get('code'), str(body.get('msg'))[:36], c))

    st, body = s.post('/goods/add', {'goodsNo': '   ', 'goodsName': '   ',
                                     'goodsCategory': 'x', 'unit': '箱', 'price': 1,
                                     'supplierId': 1, 'status': 1})
    c = q1("select count(*) c from goods where id>%s and trim(goods_no)=''", (base_gd,))['c']
    check('G5 goods 纯空格编号应被拒', body.get('code') != 200 and c == 0,
          'code=%s msg=%s DB空白编号=%d' % (body.get('code'), str(body.get('msg'))[:36], c))

    cleanup()
    print('\n  探针数据已清理（MNTEST-RULE 前缀 + 空名残留）')

    ok = sum(1 for _, ok_, _ in RESULTS if ok_ is True)
    soft = sum(1 for _, ok_, _ in RESULTS if ok_ is False)
    print('\n硬结论: %d 通过 / %d 异常；观察项 %d' % (ok, soft, len(RESULTS) - ok - soft))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
