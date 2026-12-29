#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""种子行数指纹：导出/校验当前库 27 张表的行数，与仓库内快照比对。

为什么要有：`pipeline.sh` 的种子探针只断言了 SEA-001 归属、仓库 6 条、路线 4 条
这几项，种子里被误删一行、多插一行、整张表数据被清掉，建库阶段发现不了，
要等哪条用例用到它才失败。本脚本给全部表各记一个 `count(*)`，建库后逐表比对。

边界：
  - 只记行数，不做逐行 checksum（跨 MySQL 小版本 / 排序规则容易误报，维护成本大于收益）
  - 只对 `--fresh` 从零建库的库做校验（`--clone` 的开发库数据本来就会漂）

用法（在 03-source-code 目录下）：
  python ci/seed_snapshot.py --check  db/seed.snapshot.json   # 校验，差异即退出码 1
  python ci/seed_snapshot.py --update db/seed.snapshot.json   # 有意改种子后重写快照

连接参数走环境变量：DB_HOST(默认 localhost) / DB_PORT(3306) / DB_USER(root)
/ DB_NAME(默认 transport_ci) / DB_PASSWORD 或 MYSQL_PWD。
"""
import argparse
import json
import os
import sys

import pymysql


def connect():
    pw = os.environ.get("DB_PASSWORD") or os.environ.get("MYSQL_PWD") or ""
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=pw,
        database=os.environ.get("DB_NAME", "transport_ci"),
        charset="utf8mb4",
    )


def row_counts(conn, db):
    cur = conn.cursor()
    cur.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema=%s AND table_type='BASE TABLE' ORDER BY table_name",
        (db,),
    )
    tables = [r[0] for r in cur.fetchall()]
    counts = {}
    for t in tables:
        cur.execute("SELECT COUNT(*) FROM `%s`.`%s`" % (db, t))
        counts[t] = int(cur.fetchone()[0])
    return {"version": 1, "tables": counts}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write(path, data):
    # 每张表一行，方便 git diff 看清多了哪张表、哪张表行数变了
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def diff(expect, actual):
    lines = []
    e, a = expect.get("tables", {}), actual.get("tables", {})
    for t in sorted(set(e) - set(a)):
        lines.append("-  快照有、库里没有表: %s" % t)
    for t in sorted(set(a) - set(e)):
        lines.append("+  库里有、快照没有表: %s（%d 行）" % (t, a[t]))
    for t in sorted(set(e) & set(a)):
        if e[t] != a[t]:
            lines.append("~  行数变了: %s 快照=%s 实际=%s" % (t, e[t], a[t]))
    return lines


def main():
    ap = argparse.ArgumentParser(description="种子行数指纹校验：全表行数与快照比对")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", metavar="SNAPSHOT", help="校验快照")
    g.add_argument("--update", metavar="SNAPSHOT", help="重写快照（有意改种子时）")
    args = ap.parse_args()

    db = os.environ.get("DB_NAME", "transport_ci")
    conn = connect()
    try:
        cur = row_counts(conn, db)
    finally:
        conn.close()

    if args.update:
        write(args.update, cur)
        print("已写入种子行数快照 %s：%d 张表" % (args.update, len(cur["tables"])))
        return 0

    if not os.path.isfile(args.check):
        print("种子行数快照不存在: %s（先执行 --update）" % args.check)
        return 1
    exp = load(args.check)
    lines = diff(exp, cur)
    if lines:
        print("种子行数指纹不一致（仓库快照 vs 实际建库），共 %d 处：" % len(lines))
        for s in lines[:40]:
            print("  " + s)
        print("  … 有意改种子请随 seed 一起更新快照：python ci/seed_snapshot.py --update db/seed.snapshot.json")
        return 1
    print("种子行数指纹一致：%d 张表（与 %s 相同）" % (len(cur["tables"]), os.path.basename(args.check)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
