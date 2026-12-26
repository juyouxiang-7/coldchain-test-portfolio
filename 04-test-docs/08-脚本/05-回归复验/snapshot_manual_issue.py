# -*- coding: utf-8 -*-
"""手工测试「现场快照」——失败时跑一条命令，把复现要的东西一次抓全

为什么需要它：
    手工测试发现问题时，人最容易漏记的恰恰是排障最需要的三样——
    「当时用的哪个账号」「那一步实际发了什么请求」「库里那条记录长什么样」。
    而这三样系统里都有：sys_audit_log 的 params_digest 记的是**真实请求体**，
    所以只要知道"大概几点"，就能把用户点过的每一步原样还原。

用法：
    # 出问题了，在终端跑（默认抓最近 20 分钟）
    python _自动化/05-回归复验/snapshot_manual_issue.py --note "供应商删除后列表没刷新"

    # 指定时间窗与输出位置
    python _自动化/05-回归复验/snapshot_manual_issue.py --minutes 45 --note "采购单分页跳页空白"

产出：
    04-用例执行/manual-issues/<时间戳>-<note摘要>.md
    里面含：失败请求（result_code>=400 置顶）、窗口内新增记录、关键表计数、
             三项脏数据快检、以及一段留给你补"现象/预期/实际"的空表。

设计原则：
    - 只读，不改库（快照就该是旁观者）
    - 每段独立 try，缺表/缺列不影响其它段
    - 时间一律用数据库 NOW() 对齐，避免本机与库时区不一致
"""
import argparse
import io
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
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(ROOT, '04-用例执行', 'manual-issues')


def connect():
    return pymysql.connect(**DB_CFG)


def q(sql, args=None):
    conn = connect()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql) if args is None else cur.execute(sql, args)
            return cur.fetchall()
    finally:
        conn.close()


def safe(label, fn):
    """每段独立兜底：某张表不存在不该让整份快照失败"""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        return [{'__error__': '%s: %s' % (label, e)}]


def md_table(rows, cols=None, limit=40):
    if not rows:
        return '（无）\n'
    if '__error__' in rows[0]:
        return '> 查询失败：%s\n' % rows[0]['__error__']
    cols = cols or list(rows[0].keys())
    out = ['| ' + ' | '.join(cols) + ' |',
           '|' + '|'.join(['---'] * len(cols)) + '|']
    for r in rows[:limit]:
        out.append('| ' + ' | '.join(
            str(r.get(c) if r.get(c) is not None else '') for c in cols) + ' |')
    if len(rows) > limit:
        out.append('| … | 其余 %d 行略 |' % (len(rows) - limit))
    return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--minutes', type=int, default=20, help='回看多少分钟（默认 20）')
    ap.add_argument('--note', default='', help='一句话描述你遇到的问题')
    ap.add_argument('--operator', default='', help='只抓某个账号的操作（可选）')
    a = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    now = datetime.now()
    slug = re.sub(r'[^\w\u4e00-\u9fa5]+', '-', a.note)[:30].strip('-') or 'issue'
    path = os.path.join(OUT_DIR, '%s-%s.md' % (now.strftime('%Y%m%d-%H%M%S'), slug))

    minute_filter = "create_time >= DATE_SUB(NOW(), INTERVAL %d MINUTE)" % a.minutes
    op_filter = (" AND operator = '%s'" % a.operator.replace("'", "''")) if a.operator else ''

    L = []
    L.append('# 手工测试问题快照\n')
    L.append('| 项 | 值 |')
    L.append('|---|---|')
    L.append('| 快照时间 | %s |' % now.strftime('%Y-%m-%d %H:%M:%S'))
    L.append('| 回看窗口 | 最近 %d 分钟 |' % a.minutes)
    L.append('| 用户备注 | %s |' % (a.note or '（未填）'))
    L.append('| 账号过滤 | %s |' % (a.operator or '（全部）'))
    L.append('')
    L.append('> 用法：把本文件路径发给我即可。下面的审计记录还原了你点过的每一步，')
    L.append('> 我据此能直接定位到接口、请求体与库内状态，不用你再描述细节。\n')

    # ---------- 1. 失败请求（最有价值，置顶） ----------
    L.append('## 1. 窗口内失败请求（result_code >= 400）\n')
    rows = safe('audit_fail', lambda: q(
        "select id, create_time, operator, http_method, endpoint, result_code,"
        " left(params_digest, 300) as params"
        " from sys_audit_log where %s%s and result_code >= 400 order by id desc limit 40"
        % (minute_filter, op_filter)))
    L.append(md_table(rows))
    if rows and '__error__' not in rows[0] and not rows:
        L.append('> 没有失败请求。若你看到的是页面显示问题（缺列/错位/文案怪），')
        L.append('> 那本来就不会产生 4xx —— 继续看下面的新增记录和截图即可。\n')

    # ---------- 2. 全部操作流水 ----------
    L.append('## 2. 窗口内全部写操作（按时间倒序）\n')
    rows = safe('audit_all', lambda: q(
        "select id, create_time, operator, http_method, endpoint, result_code,"
        " left(params_digest, 200) as params"
        " from sys_audit_log where %s%s order by id desc limit 60"
        % (minute_filter, op_filter)))
    L.append(md_table(rows))

    # ---------- 3. 窗口内新增的业务记录 ----------
    L.append('## 3. 窗口内新增的业务记录\n')
    targets = [
        ('采购单', "select id, order_no, supplier_id, total_amount, order_status, payment_status, create_time"
                  " from purchase_order where %s order by id desc limit 20" % minute_filter),
        ('运输任务', "select id, task_no, order_no, route_id, vehicle_id, driver_id, task_status, create_time"
                    " from transport_task where %s order by id desc limit 20" % minute_filter),
        ('温度记录', "select id, task_id, vehicle_plate, temperature, humidity, record_time"
                    " from temperature where %s order by id desc limit 20" % minute_filter),
        ('报关单', "select id, declaration_no, order_no, customs_status, create_time"
                  " from customs_declaration where %s order by id desc limit 20" % minute_filter),
        ('供应商', "select id, supplier_name, deleted, create_time from supplier where %s"
                  " order by id desc limit 20" % minute_filter),
        ('商品', "select id, goods_no, goods_name, supplier_id, stock, deleted, create_time"
                " from goods where %s order by id desc limit 20" % minute_filter),
        ('运输异常', "select id, task_id, exception_type, handle_status, create_time"
                    " from transport_exception where %s order by id desc limit 20" % minute_filter),
    ]
    for name, sql in targets:
        L.append('### %s\n' % name)
        L.append(md_table(safe(name, lambda s=sql: q(s))))

    # ---------- 4. 关键表当前规模 ----------
    L.append('## 4. 关键表当前规模\n')
    L.append(md_table(safe('counts', lambda: q(
        "select 'purchase_order' t, count(*) c from purchase_order"
        " union all select 'transport_task', count(*) from transport_task"
        " union all select 'temperature', count(*) from temperature"
        " union all select 'customs_declaration', count(*) from customs_declaration"
        " union all select 'supplier', count(*) from supplier"
        " union all select 'goods', count(*) from goods"
        " union all select 'sys_audit_log', count(*) from sys_audit_log"))))

    # ---------- 5. 三项脏数据快检 ----------
    L.append('## 5. 脏数据快检\n')
    checks = [
        ('车辆状态与任务不一致',
         "select v.id, v.plate_no, v.vehicle_status,"
         " (select count(*) from transport_task t where t.vehicle_id=v.id and t.deleted=0"
         "   and t.task_status in (0,1)) active_tasks"
         " from vehicle v where (v.vehicle_status=1 and not exists("
         "   select 1 from transport_task t where t.vehicle_id=v.id and t.deleted=0"
         "   and t.task_status in (0,1)))"
         " or (v.vehicle_status=0 and exists(select 1 from transport_task t"
         "   where t.vehicle_id=v.id and t.deleted=0 and t.task_status=1)) limit 20"),
        ('孤儿温度（任务已删）',
         "select count(*) orphan_temp from temperature te where not exists("
         " select 1 from transport_task t where t.task_no=te.task_id and t.deleted=0)"),
        ('测试前缀残留（MNTEST / UISEED / R3T 等）',
         "select 'supplier' t, count(*) c from supplier where supplier_name like '%MNTEST%'"
         " union all select 'goods', count(*) from goods where goods_name like '%MNTEST%'"
         " union all select 'purchase_order', count(*) from purchase_order where order_no like '%MNTEST%'"
         "   or remark like '%MNTEST%'"
         " union all select 'transport_task', count(*) from transport_task where remark like '%MNTEST%'"
         "   or task_no like '%MNTEST%'"),
    ]
    for name, sql in checks:
        L.append('### %s\n' % name)
        L.append(md_table(safe(name, lambda s=sql: q(s))))

    # ---------- 6. 留给人补的三行 ----------
    L.append('## 6. 需要你补的（只有这三行，其余上面都自动抓了）\n')
    L.append('| 项 | 内容 |')
    L.append('|---|---|')
    L.append('| 账号 / 页面 | 例：admin / supplier.html |')
    L.append('| 你期望发生什么 | 例：点删除应提示「被 N 张采购单引用，无法删除」 |')
    L.append('| 实际发生了什么 | 例：toast 显示「删除成功」，但列表里还在 |')
    L.append('')
    L.append('> 有截图更好：放到 `img/manual-<日期>/` 下，在下面写文件名即可。')
    L.append('> 截图比文字有用，尤其是 toast 文案、表格错位、控制台报错。\n')

    with io.open(path, 'w', encoding='utf-8', newline='') as f:
        f.write('\n'.join(L))

    print('快照已生成：%s' % path)
    print('把它（或路径）发给我即可；如需连截图一起，截图放 img/manual-<日期>/')
    return 0


if __name__ == '__main__':
    sys.exit(main())
