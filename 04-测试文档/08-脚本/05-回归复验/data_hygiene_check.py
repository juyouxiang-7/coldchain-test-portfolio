#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据卫生巡检（data hygiene check）——开工预检前置步骤
企业模式：脏数据在开工时发现，而不是测试时踩到。
用法：python _自动化/05-回归复验/data_hygiene_check.py   （exit 0=干净 / 1=有脏数据）
"""
import sys

import pymysql

# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
CHECKS = [
    ("孤儿温度记录（指向已删除任务）",
     "SELECT COUNT(*) FROM temperature tp LEFT JOIN transport_task t "
     "ON tp.task_id=t.task_no WHERE t.id IS NULL"),
    ("孤儿采购明细（指向已删除订单）",
     "SELECT COUNT(*) FROM purchase_order_item poi LEFT JOIN purchase_order po "
     "ON poi.order_no=po.order_no WHERE po.id IS NULL"),
    ("ESC/探针残留车辆（状态 NULL 或 TH-ESC 前缀）",
     "SELECT COUNT(*) FROM vehicle WHERE vehicle_status IS NULL OR plate_no LIKE '%ESC%'"),
    ("司机车牌引用不存在的车辆",
     "SELECT COUNT(*) FROM driver d WHERE d.vehicle_plate<>'' AND d.vehicle_plate IS NOT NULL "
     "AND d.vehicle_plate NOT IN (SELECT plate_no FROM vehicle)"),
    ("司机-车辆双向绑定不一致",
     "SELECT COUNT(*) FROM vehicle v LEFT JOIN driver d ON d.id=v.driver_id "
     "AND d.vehicle_plate=v.plate_no WHERE v.driver_id IS NOT NULL AND d.id IS NULL"),
    ("司机侧车牌有值但车辆侧未指回（双向撕裂·反向）",
     "SELECT COUNT(*) FROM driver d JOIN vehicle v ON v.plate_no=d.vehicle_plate "
     "WHERE d.vehicle_plate IS NOT NULL AND d.vehicle_plate<>'' AND (v.driver_id IS NULL OR v.driver_id<>d.id)"),
    ("TK/PO 纯数字探针残留任务（仅存活数据，F-08 软删行不算脏）",
     "SELECT COUNT(*) FROM transport_task WHERE task_no REGEXP '^TK[0-9]+$' AND deleted=0"),
    ("车辆状态与任务不一致（状态1但无进行中任务 / 运输中任务但状态0，BUG-87 防漂移）",
     "SELECT (SELECT COUNT(*) FROM vehicle v WHERE v.vehicle_status=1 AND NOT EXISTS "
     "(SELECT 1 FROM transport_task t WHERE t.vehicle_id=v.id AND t.task_status IN (0,1) AND t.deleted=0)) "
     "+ (SELECT COUNT(*) FROM vehicle v WHERE v.vehicle_status=0 AND EXISTS "
     "(SELECT 1 FROM transport_task t WHERE t.vehicle_id=v.id AND t.task_status=1 AND t.deleted=0))"),
    ("BATCH 前缀残留通关记录",
     "SELECT COUNT(*) FROM customs_declaration WHERE order_no LIKE 'BATCH%'"),
    ("监控记录指向已删除任务（monitor.task_id 存数值 id，混存口径与 temperature 的 taskNo 不同——BUG-22 延伸）",
     "SELECT COUNT(*) FROM transport_monitor m LEFT JOIN transport_task t "
     "ON m.task_id=t.id WHERE t.id IS NULL"),
    ("驾驶指向不存在 goods 的采购明细",
     "SELECT COUNT(*) FROM purchase_order_item poi LEFT JOIN goods g "
     "ON poi.goods_id=g.id WHERE g.id IS NULL"),
    ("孤儿溯源记录（trace_record 指向已删除任务，TD-01 防累积）",
     "SELECT COUNT(*) FROM trace_record tr LEFT JOIN transport_task t "
     "ON tr.task_no=t.task_no WHERE t.id IS NULL"),
]


def main():
    conn = pymysql.connect(**DB)
    problems = 0
    print("=" * 64)
    print("数据卫生巡检 data hygiene check")
    print("=" * 64)
    try:
        for name, sql in CHECKS:
            with conn.cursor() as cur:
                cur.execute(sql)
                cnt = cur.fetchone()[0]
            status = "OK  " if cnt == 0 else "DIRTY"
            if cnt:
                problems += 1
            print(f"[{status}] {name}: {cnt}")
    finally:
        conn.close()
    print("-" * 64)
    if problems:
        print(f"结果：{problems} 项脏数据，请先清理再开始测试")
        print("清理参考：db/03-基线数据/seed_baseline.sql（基线恢复）")
        sys.exit(1)
    print("结果：数据卫生全部通过，可开始测试")
    sys.exit(0)


if __name__ == "__main__":
    main()
