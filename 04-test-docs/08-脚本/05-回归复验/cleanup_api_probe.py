# -*- coding: utf-8 -*-
"""接口自动化探针残留清理（2026-11-22）

背景：接口用例每次跑都会留下探针数据，巡检三项会变脏——
  · 车辆：plate_no 含 ESC / vehicle_status IS NULL（批A、批B 越权与逃逸探针）
  · 任务：task_no 形如 TK+纯数字（批C/批D 造数未打标签）
  · 通关：order_no 以 BATCH 开头（批D 批量造数）

本脚本按巡检的同一口径圈定，先备份 JSON 再删除（子表→任务→通关→车辆），跑完复验。
用法：python _自动化/05-回归复验/cleanup_api_probe.py
"""
import json
import sys
from datetime import datetime

import pymysql

# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
BACKUP = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                      'backup_apiprobe_%s.json' % datetime.now().strftime('%Y%m%d_%H%M%S'))

TASK_WHERE = "task_no REGEXP '^TK[0-9]+$' AND deleted=0"
VEH_WHERE = "(vehicle_status IS NULL OR plate_no LIKE '%ESC%')"
DECL_WHERE = "order_no LIKE 'BATCH%'"


def main():
    conn = pymysql.connect(**DB_CFG)
    cur = conn.cursor(pymysql.cursors.DictCursor)

    def rows(sql):
        cur.execute(sql)
        return cur.fetchall()

    def ex(sql):
        cur.execute(sql)
        return cur.rowcount

    tasks = rows('select * from transport_task where ' + TASK_WHERE)
    vehs = rows('select * from vehicle where ' + VEH_WHERE)
    decls = rows('select * from customs_declaration where ' + DECL_WHERE)

    task_ids = ','.join(str(t['id']) for t in tasks) or '0'
    task_nos = ','.join("'%s'" % t['task_no'] for t in tasks) or "''"

    backup = {'transport_task': tasks, 'vehicle': vehs, 'customs_declaration': decls}
    for tbl, sql in [
        ('temperature', 'select * from temperature where task_id in (%s)' % task_nos),
        ('transport_exception', 'select * from transport_exception where task_id in (%s)' % task_ids),
        ('transport_notice', 'select * from transport_notice where task_id in (%s)' % task_ids),
        ('driver_message', 'select * from driver_message where task_id in (%s)' % task_ids),
        ('transport_monitor', 'select * from transport_monitor where task_id in (%s)' % task_ids),
        ('trace_record', 'select * from trace_record where task_no in (%s)' % task_nos),
    ]:
        backup[tbl] = rows(sql)

    total = sum(len(v) for v in backup.values())
    print('== 待清理 %d 行（备份 %s）==' % (total, BACKUP))
    for k, v in backup.items():
        if v:
            print('  %-22s %d' % (k, len(v)))
    with open(BACKUP, 'w', encoding='utf-8') as f:
        json.dump(backup, f, ensure_ascii=False, default=str, indent=1)

    n = 0
    for tbl in ['temperature', 'transport_exception', 'transport_notice',
                'driver_message', 'transport_monitor', 'trace_record']:
        ids = [str(r['id']) for r in backup[tbl]]
        if ids:
            n += ex('delete from %s where id in (%s)' % (tbl, ','.join(ids)))
    n += ex('delete from transport_task where ' + TASK_WHERE)
    n += ex('delete from customs_declaration where ' + DECL_WHERE)

    # 车辆可能仍被剩余任务引用（外键），逐台判断后再删，避免整批失败
    veh_deleted = 0
    for v in vehs:
        used = rows("select count(*) c from transport_task where vehicle_id=%d" % v['id'])[0]['c']
        if used:
            print('  [跳过] 车辆 %s 仍被 %d 个任务引用' % (v['plate_no'], used))
            continue
        veh_deleted += ex('delete from vehicle where id=%d' % v['id'])
    n += veh_deleted

    print('== 删除 %d 行，复验 ==' % n)
    left = {
        '任务': rows('select count(*) c from transport_task where ' + TASK_WHERE)[0]['c'],
        '车辆': rows('select count(*) c from vehicle where ' + VEH_WHERE)[0]['c'],
        '通关': rows('select count(*) c from customs_declaration where ' + DECL_WHERE)[0]['c'],
    }
    for k, v in left.items():
        print('  %-4s 残留 %d' % (k, v))
    conn.close()
    return 0 if not any(left.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
