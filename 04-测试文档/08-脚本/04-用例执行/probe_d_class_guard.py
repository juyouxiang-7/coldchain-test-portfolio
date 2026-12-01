# -*- coding: utf-8 -*-
"""
D 类（账户/配置）危险操作保护探针：BUG-132/133/134 修复验证

规则来源（page-class-rules.md D-R4 + BUG-109 先例）：
  ① 不可删除/停用/降级当前登录账号（BUG-109 delete 侧已有，BUG-132 补 update 侧）
  ② 系统至少保留一个管理员（ADMIN count <= 1 时不可降级/删除最后一个 ADMIN）
  ③ 角色删除顺序：先判存在 → 删角色（含在用校验）→ 成功后才清权限关联（BUG-133）
  ④ 删不存在实体给业务语义 400，不报 500/假成功（BUG-134，与 BUG-128 口径对齐）
  ⑤ R4 拦截文案对齐：被引用删除的 400 文案说清引用方与数量

判定口径：
  「应拒绝」必须 4xx 且 DB 未变；「应允许」必须 200 且 DB 落地/清理。
  全部用 MNTEST-RULE 造数管理员验证规则，真实 admin 只做"只读目标"（请求均被拒）。

⚠️ 首跑事故记录（2026-11-22）：初版 D6/D7 时序有误——造数管理员在场时 ADMIN count=2，
  真实 admin 并非「最后一个」，旧断言却期望"降级/删除 admin 被拒"，结果守卫正确放行，
  admin 被降级后连删，sys_user 中 admin 行丢失。已通过 V3 种子基线元数据 + 注册接口取
  <ADMIN_PASSWORD> 密码哈希重建（id=124）。教训：①探针动真实账号前先算清不变量场景是否成立；
  ②cleanup 现含保底复位 admin（role_id=1, status=1）；③"最后一个管理员"场景无法在
  不触碰真实 admin 下动态构造，改为静态断言 + 自我路径闭环验证。

清理：MNTEST-RULE 前缀用户/角色。
"""
import json
import os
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


def cleanup_db():
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor() as cur:
            cur.execute("delete from sys_user where username like %s", (TAG + '%',))
            cur.execute("delete from sys_role where role_code like %s", (TAG + '%',))
        conn.commit()
    finally:
        conn.close()


def cleanup():
    print('\n[清理]')
    # 保底复位：无论探针中途在哪儿断掉，admin 必须回到 ADMIN/启用态（2026-11-22 教训：
    # D6 时序缺陷曾把真实 admin 降级+删除，靠种子 SQL + 注册接口取哈希才救回）
    ex("update sys_user set role_id=1, status=1 where username='admin'")
    cleanup_db()
    left = qv("select count(*) from sys_user where username like %s", (TAG + '%',))
    left += qv("select count(*) from sys_role where role_code like %s", (TAG + '%',))
    print('  MNTEST-RULE 残留 = %d, admin 复位完成' % left)


def main():
    cleanup_db()
    admin = Sess()
    assert admin.login('admin', _ADMIN), 'admin 登录失败'
    print('admin 登录成功\n')
    admin_id = qv("select id from sys_user where username='admin'")
    role2_users = qv("select count(*) from sys_user where role_id=2")
    assert role2_users > 0, '前置失败：role 2 (DISPATCHER) 下无用户，D4 无法验证'

    print('== D1~D2 用户删除保护（BUG-109 回归 + BUG-134） ==')
    st, body = admin.req('DELETE', '/user/delete/%d' % admin_id)
    expect('D1 admin 不能删除自己', body.get('code') != 200 and '不能删除当前登录账号' in str(body.get('msg', '')),
           brief(body))
    expect('D1b admin 仍存在', qv("select count(*) from sys_user where username='admin'") == 1)

    st, body = admin.req('DELETE', '/user/delete/99999999')
    expect('D2 删不存在用户 → 400 业务语义（BUG-134，修复前 500）',
           body.get('code') == 400 and '不存在或已被删除' in str(body.get('msg', '')), brief(body))

    print('\n== D3~D4 角色删除保护（BUG-133） ==')
    st, body = admin.req('DELETE', '/role/99999999')
    expect('D3 删不存在角色 → 400 业务语义（修复前假成功「删除成功」）',
           body.get('code') == 400 and '不存在或已被删除' in str(body.get('msg', '')), brief(body))

    perm_before = qv("select count(*) from sys_role_permission where role_id=2")
    st, body = admin.req('DELETE', '/role/2')
    perm_after = qv("select count(*) from sys_role_permission where role_id=2")
    expect('D4 删在用角色 → 400 业务拒绝（与 supplier/goods 等业务层引用拦截同口径）',
           body.get('code') == 400 and '无法删除' in str(body.get('msg', '')),
           brief(body))
    expect('D4b 被拒后权限关联保持原样（修复前先清权限=部分执行）', perm_after == perm_before,
           'before=%s after=%s' % (perm_before, perm_after))
    expect('D4c 角色 2 仍存在', qv("select count(*) from sys_role where id=2") == 1)

    print('\n== D5~D8 自我/最后管理员保护（BUG-132，MNTEST 造数管理员） ==')
    uname = TAG + '-admin-%d' % (int(time.time()) % 100000)
    st, body = admin.req('POST', '/user/add',
                         {'username': uname, 'password': 'RuleAdmin#2026', 'realName': '探针管理员',
                          'roleId': 1, 'status': 1})
    expect('D5a 造数管理员创建成功', body.get('code') == 200, brief(body))
    probe_uid = qv("select id from sys_user where username=%s", (uname,))
    probe = Sess()
    assert probe.login(uname, 'RuleAdmin#2026'), '造数管理员登录失败'

    st, body = probe.req('PUT', '/user/update', {'id': probe_uid, 'roleId': 3})
    expect('D5 管理员不能修改自己的角色（BUG-132，修复前 200 自我降级）',
           body.get('code') == 400 and '不能修改自己的角色' in str(body.get('msg', '')), brief(body))
    expect('D5b DB 未变', q1("select role_id from sys_user where id=%s", (probe_uid,))['role_id'] == 1)

    # 时序说明（2026-11-22 首跑教训）：造数管理员在场时 ADMIN count=2，真实 admin 并非
    # 「最后一个」——此场景下降级/删除 admin 本就合法，旧断言把它当非法导致 admin 被真删。
    # 现序列只验证「守卫不误伤」（降级后立即复位），唯一管理员场景走静态断言+自我路径。
    st, body = probe.req('PUT', '/user/update', {'id': admin_id, 'roleId': 3})
    expect('D6 双管理员场景：降级另一管理员被允许（守卫不误伤）', body.get('code') == 200, brief(body))
    st, body = probe.req('PUT', '/user/update', {'id': admin_id, 'roleId': 1})
    expect('D6b 立即复位 admin 角色', body.get('code') == 200
           and q1("select role_id from sys_user where id=%s", (admin_id,))['role_id'] == 1, brief(body))

    src_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..',
                            'src', 'main', 'java', 'com', 'example', 'coldchain',
                            'controller', 'SysUserController.java')
    src = open(src_path, encoding='utf-8').read()
    guard_last_admin = '至少保留一个管理员' in src and 'countUsersByRoleId' in src
    expect('D7 [静态] 「最后一个管理员」守卫存在于 update/delete 双入口', guard_last_admin,
           '源码含 countUsersByRoleId + 至少保留一个管理员 文案（该场景无法在不触碰真实 admin 下动态构造）')
    st, body = admin.req('PUT', '/user/update', {'id': admin_id, 'roleId': 3})
    expect('D7b 唯一管理员自我降级路径被拦（自我保护即不变量闭环）',
           body.get('code') == 400 and '不能修改自己的角色' in str(body.get('msg', '')), brief(body))
    expect('D7c admin 仍存在且为 ADMIN',
           q1("select role_id, status from sys_user where id=%s", (admin_id,))['role_id'] == 1)

    print('\n== D8 守卫不误伤：删非最后一个管理员（正常路径） ==')
    st, body = admin.req('DELETE', '/user/delete/%d' % probe_uid)
    expect('D8 非最后一个管理员可删', body.get('code') == 200, brief(body))
    expect('D8b DB 已删', qv("select count(*) from sys_user where id=%s", (probe_uid,)) == 0)

    print('\n== D9~D11 R4 拦截文案对齐（只读引用，删除均被拒） ==')
    wh = q1("select w.id, w.warehouse_name, (select count(*) from purchase_order po where po.warehouse_id=w.id) n"
            " from warehouse w where exists(select 1 from purchase_order po where po.warehouse_id=w.id)"
            " order by n desc limit 1")
    st, body = admin.req('DELETE', '/warehouse/%d' % wh['id'])
    expect('D9 被引用仓库 → 400 文案含「采购订单」+ 数量（修复前 409 通用文案）',
           body.get('code') == 400 and '采购订单' in str(body.get('msg', '')) and str(wh['n']) in str(body.get('msg', '')),
           brief(body))

    rt = q1("select r.id, (select count(*) from transport_task t where t.route_id=r.id) nt"
            " from transport_route r where exists(select 1 from transport_task t where t.route_id=r.id)"
            " order by nt desc limit 1")
    st, body = admin.req('DELETE', '/route/%d' % rt['id'])
    expect('D10 被引用路线 → 400 文案含「运输任务」',
           body.get('code') == 400 and '运输任务' in str(body.get('msg', '')), brief(body))

    nd = q1("select n.id, (select count(*) from transport_route_node rn where rn.node_id=n.id) nr"
            " from logistics_node n where exists(select 1 from transport_route_node rn where rn.node_id=n.id)"
            " order by nr desc limit 1")
    st, body = admin.req('DELETE', '/logisticsNode/%d' % nd['id'])
    expect('D11 被引用节点 → 400 文案含「运输路线」',
           body.get('code') == 400 and '运输路线' in str(body.get('msg', '')), brief(body))

    print('\n== D12 角色删除成功路径 + 唯一索引兜底 ==')
    rcode = TAG + '-R%d' % (int(time.time()) % 100000)
    st, body = admin.req('POST', '/role/add', {'roleName': '探针角色', 'roleCode': rcode, 'permissionIds': []})
    expect('D12a 造数角色创建成功', body.get('code') == 200, brief(body))
    rid = qv("select id from sys_role where role_code=%s", (rcode,))
    st, body = admin.req('POST', '/role/add', {'roleName': '探针角色2', 'roleCode': rcode, 'permissionIds': []})
    expect('D12b 角色编码重复 → 业务拒绝（BUG-127 系列唯一性）',
           body.get('code') != 200 and '已存在' in str(body.get('msg', '')), brief(body))
    st, body = admin.req('DELETE', '/role/%d' % rid)
    expect('D12c 未被引用的角色可删', body.get('code') == 200, brief(body))
    expect('D12d DB 已删', qv("select count(*) from sys_role where id=%s", (rid,)) == 0)

    cleanup()

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print('\n========== D 类探针结果: %d/%d ==========' % (passed, total))
    for title, ok, detail in RESULTS:
        if not ok:
            print('  [FAIL] ' + title + ('  | ' + detail if detail else ''))
    raise SystemExit(0 if passed == total else 1)


if __name__ == '__main__':
    main()
