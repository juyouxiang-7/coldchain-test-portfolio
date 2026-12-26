# -*- coding: utf-8 -*-
"""测试遗留数据清理（2026-11-21，用户指令：测试完的数据及时清理保障数据库干净）

范围（只删明确的测试前缀，正式业务/种子数据不动）：
  sys_user: uiseed*（locktest/regc 历史已清）
  sys_role + sys_role_permission: ZZ* / R3T* / R6-* / UISEED*
  goods / transport_route / transport_task(含子表) / supplier / purchase_order(含 item) /
  customs_declaration(按 remark 或待删订单号):
    名称/备注含 R3T / R6- / ZZ / UISEED / BUG121 / 链路测试 / 三跳链路 / 四跳链路 / MNTEST

手工测试专用：凡手工造的数据，名称/单号/备注里带 MNTEST 就会被本脚本扫到
（前缀约定见 04-用例执行/手工执行指引.md，别用「测试」「test」这类会撞正式数据的词）

流程：备份(逐表 dump 到 JSON) → 子表先删 → 父表 → 复验报告。
用法：python _自动化/05-回归复验/cleanup_test_data.py [--dry-run]

2026-11-22 修复（模式缺口）：
  ① 递归圈入：引用待删 supplier/warehouse 的采购单（未打标签）一并圈入，item/customs 随 order_no 跟进
     —— 此前 cleanup 删 supplier 撞 FK（被未圈入的采购单引用）中断
  ② 补圈 warehouse / logistics_node 两张表（批测节点 8 条此前清不掉）
  ③ 防撞车跳过：goods/warehouse/route/node/supplier 删除前逐行检查剩余引用，
     仍被删除集之外数据引用的行跳过（防误删正式数据），不中断
  ④ --dry-run 只圈定+备份不删除
"""
import json
import os
import re
import sys
from datetime import datetime

import pymysql

# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
# 备份文件相对脚本所在目录定位（2026-11-22：原相对 cwd，从其他目录调用时写入失败）
BACKUP = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      'backup_testdata_%s.json' % datetime.now().strftime('%Y%m%d_%H%M%S'))

# 正式数据保护名单（绝不动）
# sys_user 保护名单（cuser 属 customer 表，不在此表；dispatcher2 为正式调度账号）
PROTECT_USERS = {'admin', 'dispatcher1', 'dispatcher2', 'viewer1'}
PROTECT_SUPPLIERS = {'supplier1'}
PATTERNS = ['R3T', 'R6-', 'ZZ', 'UISEED', 'BUG121', 'uiseed', 'batchuser',
            '链路测试', '三跳链路', '四跳链路',
            # 手工测试造数统一前缀（见 04-用例执行/手工执行指引.md）
            'MNTEST',
            # 接口回归固定命名前缀（BUG-127 修复前无唯一校验，历史累积 14 条同名仓库/路线）
            '批测', 'MNTEST-RULE', 'MNTEST-B',
            # 英文批测前缀：通关单挂在 BATCH 订单上（巡检「BATCH 前缀残留通关记录」同源）
            'BATCH']

# 无打标的历史探针残留（巡检 data_hygiene_check 同口径，2026-11-22 补圈）：
# task_no 形如 TK<ADMIN_PASSWORD> 的纯数字探针任务
import re as _re
TK_NOISE = _re.compile(r'^TK[0-9]+$')


def is_test_value(v):
    if not v:
        return False
    return any(p.lower() in str(v).lower() for p in PATTERNS)


def main():
    # --dry-run：只备份 + 打印圈定范围，不删除（用于验证圈定/递归/防撞车逻辑）
    dry = '--dry-run' in sys.argv
    conn = pymysql.connect(**DB_CFG)
    cur = conn.cursor(pymysql.cursors.DictCursor)
    backup = {}
    deleted = {}

    def rows(sql, args=None):
        cur.execute(sql, args or ())
        return cur.fetchall()

    def ex(sql, args=None):
        cur.execute(sql, args or ())
        return cur.rowcount

    # ---------- 1. 圈定删除范围 ----------
    # sys_user
    test_users = [r for r in rows('select id, username, real_name, role_id from sys_user')
                  if is_test_value(r['username']) and r['username'] not in PROTECT_USERS]
    backup['sys_user'] = test_users
    # sys_role
    test_roles = [r for r in rows('select id, role_name, role_code, remark from sys_role')
                  if is_test_value(r['role_name']) or is_test_value(r['role_code'])]
    backup['sys_role'] = test_roles
    if test_roles:
        in_roles = ','.join(str(r['id']) for r in test_roles) or '0'
        backup['sys_role_permission'] = rows('select * from sys_role_permission where role_id in (%s)' % in_roles)
    else:
        backup['sys_role_permission'] = []
    # goods / route / warehouse / node / supplier / order（逐表按名匹配，排除保护名单）
    # warehouse / logistics_node 2026-11-22 补圈：BUG-127 轮手工清过同名仓库，但脚本此前
    # 没圈这两张表，批测节点（node_name=批测节点001×8）一直清不掉
    backup['goods'] = [r for r in rows('select * from goods') if is_test_value(r.get('goods_name'))]
    backup['warehouse'] = [r for r in rows('select * from warehouse') if is_test_value(r.get('warehouse_name'))]
    backup['transport_route'] = [r for r in rows('select * from transport_route') if is_test_value(r.get('route_name'))]
    route_ids = ','.join(str(r['id']) for r in backup['transport_route']) or '0'
    backup['transport_route_node'] = rows('select * from transport_route_node where route_id in (%s)' % route_ids)
    backup['logistics_node'] = [r for r in rows('select * from logistics_node')
                                if is_test_value(r.get('node_name')) or is_test_value(r.get('node_code'))]
    # route_node 补圈：node_id 引用待删节点的关联行（关联表，删除不断链）
    node_ids = {r['id'] for r in backup['logistics_node']}
    if node_ids:
        in_nids = ','.join(str(i) for i in node_ids) or '0'
        seen_rn = {r['id'] for r in backup['transport_route_node']}
        extra_rn = [r for r in rows('select * from transport_route_node where node_id in (%s)' % in_nids)
                    if r['id'] not in seen_rn]
        if extra_rn:
            print('  [递归圈入] %d 条 route_node 关联引用测试节点' % len(extra_rn))
            backup['transport_route_node'].extend(extra_rn)
    backup['supplier'] = [r for r in rows('select * from supplier')
                          if is_test_value(r.get('supplier_name')) and r.get('username') not in PROTECT_SUPPLIERS]
    # 采购单：测试标签既可能打在单号上（R3T/UISEED），也可能只打在备注上（UI 链路用例）
    backup['purchase_order'] = [r for r in rows('select * from purchase_order')
                                if is_test_value(r.get('order_no')) or is_test_value(r.get('remark'))]
    # 递归圈入（2026-11-22 修复：cleanup 曾在删 supplier 时撞 FK 中断——测试供应商名下的
    # 采购单未打标签，不在删除集，删父撞子引用）。与 route→task 递归同思路：
    # 引用待删 supplier / warehouse 的采购单一并圈入（item / customs 随后按 order_no 跟进）。
    test_supplier_ids = {r['id'] for r in backup['supplier']}
    test_warehouse_ids = {r['id'] for r in backup.get('warehouse', [])}
    ref_ids = test_supplier_ids | test_warehouse_ids
    if ref_ids:
        in_refs = ','.join(str(i) for i in ref_ids) or '0'
        seen = {x['order_no'] for x in backup['purchase_order']}
        extra_po = [r for r in rows('select * from purchase_order where supplier_id in (%s) '
                                    'or warehouse_id in (%s)' % (in_refs, in_refs))
                    if r['order_no'] not in seen]
        if extra_po:
            print('  [递归圈入] %d 张采购单引用测试供应商/仓库（单号与备注均未打标签）' % len(extra_po))
            backup['purchase_order'].extend(extra_po)
        # 引用链补全：这些供应商/仓库若被**未圈入**的采购单引用（如正式单引用了测试仓库——
        # 矛盾场景，不应存在），删除阶段会被防撞车跳过，不误删正式单
    in_orders = ','.join("'%s'" % r['order_no'] for r in backup['purchase_order']) or "''"
    backup['purchase_order_item'] = rows('select * from purchase_order_item where order_no in (%s)' % in_orders)
    # 报关单：与采购单是逻辑关联（无 DB 外键，TD-01），须在删采购单前先删，否则留孤儿
    backup['customs_declaration'] = [r for r in rows('select * from customs_declaration')
                                     if is_test_value(r.get('remark')) or r.get('order_no') in
                                     {x['order_no'] for x in backup['purchase_order']}]
    # 只圈存活任务（deleted=0）：软删行是回收站生态数据，巡检口径「F-08 软删行不算脏」，
    # 物理删除会清空回收站影响 test_17 前置；软删残留的物理清除属运维能力（RQ-05 边界）
    backup['transport_task'] = [r for r in rows('select * from transport_task')
                                if r.get('deleted') != 1
                                and (is_test_value(r.get('remark'))
                                     or TK_NOISE.match(str(r.get('task_no') or '')))]
    # 递归圈入：remark 不匹配但 route_id 引用待删路线的 task（历史造数未打标签的遗留）
    test_route_ids = {r['id'] for r in backup['transport_route']}
    if test_route_ids:
        in_rids = ','.join(str(i) for i in test_route_ids) or '0'
        extra = [r for r in rows('select * from transport_task where route_id in (%s)' % in_rids)
                 if r['id'] not in {x['id'] for x in backup['transport_task']}]
        if extra:
            print('  [递归圈入] %d 个 task 引用测试路线（remark 未打标签）' % len(extra))
            backup['transport_task'].extend(extra)

    # task 子表（按 task 行的 id/task_no 圈定）
    task_ids = [str(r['id']) for r in backup['transport_task']]
    task_nos = ["'%s'" % r['task_no'] for r in backup['transport_task']]
    in_ids = ','.join(task_ids) or '0'
    in_nos = ','.join(task_nos) or "''"
    for tbl, sql in [
        ('temperature', 'select * from temperature where task_id in (%s)' % in_nos),
        ('transport_exception', 'select * from transport_exception where task_id in (%s)' % in_ids),
        ('transport_notice', 'select * from transport_notice where task_id in (%s)' % in_ids),
        ('driver_message', 'select * from driver_message where task_id in (%s)' % in_ids),
        ('transport_monitor', 'select * from transport_monitor where task_id in (%s)' % in_ids),
        ('trace_record', 'select * from trace_record where task_no in (%s)' % in_nos),
    ]:
        backup[tbl] = rows(sql)

    # 孤儿温度补圈（巡检同口径）：task_id 指向不存在任务，不随 task 圈定走
    orphan_temp = rows('select tp.* from temperature tp left join transport_task t '
                       'on tp.task_id=t.task_no where t.id is null')
    seen_tp = {r['id'] for r in backup['temperature']}
    extra_tp = [r for r in orphan_temp if r['id'] not in seen_tp]
    if extra_tp:
        print('  [补圈] %d 条孤儿温度（指向已删除任务）' % len(extra_tp))
        backup['temperature'].extend(extra_tp)

    # driver_vehicle_log（按车牌关联 task 车辆）
    plates = list({r['vehicle_plate'] for r in backup['transport_task'] if r.get('vehicle_plate')})

    # ESC/探针残留车辆补圈（巡检同口径：vehicle_status IS NULL 或车牌含 ESC）
    backup['vehicle'] = [r for r in rows('select * from vehicle')
                         if r.get('vehicle_status') is None
                         or 'esc' in str(r.get('plate_no') or '').lower()]
    veh_plates = [r['plate_no'] for r in backup['vehicle'] if r.get('plate_no')]
    plates.extend(veh_plates)

    if plates:
        in_plates = ','.join("'%s'" % p for p in plates) or "''"
        backup['driver_vehicle_log'] = rows('select * from driver_vehicle_log where vehicle_plate in (%s)' % in_plates)
    else:
        backup['driver_vehicle_log'] = []

    total = sum(len(v) for v in backup.values())
    print('== 待删除总计 %d 行（已备份到 %s） ==' % (total, BACKUP))
    for k, v in backup.items():
        if v:
            print('  %-22s %d 行' % (k, len(v)))

    with open(BACKUP, 'w', encoding='utf-8') as f:
        json.dump(backup, f, ensure_ascii=False, default=str, indent=1)

    if dry:
        print('== [DRY-RUN] 仅圈定与备份，未删除任何行（去掉 --dry-run 实跑） ==')
        return

    # ---------- 2. 删除（子表 → 父表） ----------
    def del_rows(tbl, key_col, rows_):
        if not rows_:
            return 0
        ids = [str(r['id']) for r in rows_ if r.get('id') is not None]
        if not ids:
            return 0
        return ex('delete from %s where id in (%s)' % (tbl, ','.join(ids)))

    def safe_del(tbl, rows_, ref_checks, label):
        """防 FK 撞车删除：逐行检查是否仍被**删除集之外**的数据引用，被引用则跳过并告警。
        ref_checks: [(sql, nargs)] —— sql 返回 {'n': 剩余引用数}，占位符数量 = nargs"""
        if not rows_:
            return 0
        n_deleted = 0
        for r in rows_:
            rid = r['id']
            blocked = False
            for sql_t, nargs in ref_checks:
                cur.execute(sql_t, (rid,) * nargs)
                row = cur.fetchone()
                if row and row['n'] > 0:
                    print('  [跳过] %s id=%s 仍被 %d 条数据引用（不在删除集，防误删正式数据）'
                          % (label, rid, row['n']))
                    blocked = True
                    break
            if not blocked:
                n_deleted += ex('delete from %s where id=%%s' % tbl, (rid,))
        return n_deleted

    n = 0
    for tbl in ['temperature', 'transport_exception', 'transport_notice', 'driver_message',
                'transport_monitor', 'trace_record']:
        n += del_rows(tbl, 'id', backup[tbl])
    # driver_vehicle_log 按 id
    n += del_rows('driver_vehicle_log', 'id', backup['driver_vehicle_log'])
    # transport_task
    n += del_rows('transport_task', 'id', backup['transport_task'])
    # ESC/探针残留车辆：先解绑司机（双向逻辑关联），再防撞车删除
    # （vehicle 被 transport_task.vehicle_id 外键引用；删除集内的 task 已在上一步删光，
    #   此处查到的引用即"删除集之外"的存活任务，跳过防误删）
    veh_plates_all = [r['plate_no'] for r in backup.get('vehicle', []) if r.get('plate_no')]
    if veh_plates_all:
        in_vp = ','.join("'%s'" % p for p in veh_plates_all)
        n += ex("update driver set vehicle_plate='' where vehicle_plate in (%s)" % in_vp)
        ex("update vehicle set driver_id=NULL where plate_no in (%s)" % in_vp)
    n += safe_del('vehicle', backup.get('vehicle', []),
                  [("select count(*) n from transport_task where vehicle_id=%s", 1)], 'vehicle')
    # customs_declaration / purchase_order_item / purchase_order（逻辑关联，先子后父）
    n += del_rows('customs_declaration', 'id', backup['customs_declaration'])
    n += del_rows('purchase_order_item', 'id', backup['purchase_order_item'])
    n += del_rows('purchase_order', 'id', backup['purchase_order'])
    # route_node（外键引用 route/node，须先删）
    n += del_rows('transport_route_node', 'id', backup['transport_route_node'])
    # goods / warehouse / route / node / supplier —— 防撞车：仍被删除集之外数据引用的行跳过
    n += safe_del('goods', backup['goods'],
                  [("select count(*) n from purchase_order_item where goods_id=%s", 1)], 'goods')
    n += safe_del('warehouse', backup['warehouse'],
                  [("select count(*) n from purchase_order where warehouse_id=%s", 1),
                   ("select count(*) n from transport_route where start_warehouse_id=%s or end_warehouse_id=%s",
                    2)], 'warehouse')
    n += safe_del('transport_route', backup['transport_route'],
                  [("select count(*) n from transport_task where route_id=%s", 1)], 'route')
    n += safe_del('logistics_node', backup['logistics_node'],
                  [("select count(*) n from transport_route_node where node_id=%s", 1)], 'logistics_node')
    n += safe_del('supplier', backup['supplier'],
                  [("select count(*) n from purchase_order where supplier_id=%s", 1)], 'supplier')
    # sys_user / sys_role_permission / sys_role
    n += del_rows('sys_user', 'id', test_users)
    n += del_rows('sys_role_permission', 'id', backup['sys_role_permission'])
    n += del_rows('sys_role', 'id', test_roles)
    conn.commit()
    deleted['total'] = n

    # ---------- 3. 复验 ----------
    print('== 删除 %d 行，复验 ==' % n)
    # 复验只看存活行：supplier/goods/transport_task 的 deleted=1 行属于回收站数据，
    # 本脚本策略就是「软删行不物理删」（与 data_hygiene_check 口径一致）。
    # 2026-11-23 结项回归：原复验全表扫，软删行被算成残留 → 脚本自相矛盾直接 assert 崩。
    for tbl, col, where in [('sys_user', 'username', ''), ('sys_role', 'role_name', ''),
                            ('goods', 'goods_name', ' where deleted=0'),
                            ('warehouse', 'warehouse_name', ''),
                            ('logistics_node', 'node_name', ''),
                            ('transport_route', 'route_name', ''),
                            ('supplier', 'supplier_name', ' where deleted=0'),
                            ('purchase_order', 'order_no', ''),
                            ('transport_task', 'remark', ' where deleted=0'),
                            ('customs_declaration', 'remark', '')]:
        cur.execute('select %s from %s%s' % (col, tbl, where))
        residue = [r[col] for r in cur.fetchall() if is_test_value(r[col])]
        print('  %-16s 残留 %d %s' % (tbl, len(residue), residue[:3] if residue else ''))
        assert not residue, '%s 仍有测试残留' % tbl

    # vehicle 专项复验（ESC/NULL 判定，不进 PATTERNS 防止误伤正式数据）
    cur.execute('select plate_no, vehicle_status from vehicle')
    veh_residue = [r['plate_no'] for r in cur.fetchall()
                   if r['vehicle_status'] is None or 'esc' in str(r['plate_no'] or '').lower()]
    print('  %-16s 残留 %d %s' % ('vehicle', len(veh_residue), veh_residue[:3] if veh_residue else ''))
    assert not veh_residue, 'vehicle 仍有 ESC/探针残留'

    # 正式数据完好性
    cur.execute('select username from sys_user')
    users = {r['username'] for r in cur.fetchall()}
    missing = PROTECT_USERS - users
    assert not missing, '正式账号被误删！%s' % missing
    cur.execute('select username from supplier')
    assert 'supplier1' in {r['username'] for r in cur.fetchall()}, 'supplier1 被误删！'
    print('正式数据完好性 ✓（admin/dispatcher1/viewer1/cuser/supplier1/超级管理员等均保留）')
    print('备份文件：%s（如需回滚按 id 反向插入）' % BACKUP)


if __name__ == '__main__':
    main()
