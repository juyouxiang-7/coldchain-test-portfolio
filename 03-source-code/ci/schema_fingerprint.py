#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""结构指纹：导出/校验当前库的列与索引清单，与仓库内快照比对。

为什么要有：`pipeline.sh` 里的结构探针只点名了几张表、几个唯一索引和几条种子值，
别的表被删一列、丢一个索引，建库阶段发现不了，要等某条用例跑挂才知道。
本脚本把「27 张表全部列 + 全部索引」压成一个可 diff 的 JSON 快照，建库后逐项比对。

用法（在 03-source-code 目录下）：
  python ci/schema_fingerprint.py --check  db/schema.snapshot.json   # 校验，差异即退出码 1
  python ci/schema_fingerprint.py --update db/schema.snapshot.json   # 有意改结构后重写快照

连接参数走环境变量：DB_HOST(默认 localhost) / DB_PORT(3306) / DB_USER(root)
/ DB_NAME(默认 transport_ci) / DB_PASSWORD 或 MYSQL_PWD。
只记录「列名、类型、可空、索引名、索引列、是否唯一」这些跨版本稳定字段；
不记默认值、字符集排序规则、注释——避免本地 MySQL 与 CI 镜像小版本不同产生误报。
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


def fingerprint(conn, db):
    cur = conn.cursor()
    cur.execute(
        "SELECT table_name, column_name, data_type, is_nullable "
        "FROM information_schema.columns WHERE table_schema=%s",
        (db,),
    )
    cols = sorted(
        "%s.%s %s %s" % (t, c, d.lower(), "null" if n == "YES" else "notnull")
        for t, c, d, n in cur.fetchall()
    )
    cur.execute(
        "SELECT table_name, index_name, non_unique, "
        "       group_concat(column_name ORDER BY seq_in_index) "
        "FROM information_schema.statistics WHERE table_schema=%s "
        "GROUP BY table_name, index_name, non_unique",
        (db,),
    )
    idx = sorted(
        "%s.%s (%s) %s" % (t, i, cols_, "unique" if nu == 0 else "index")
        for t, i, nu, cols_ in cur.fetchall()
    )
    return {"version": 1, "columns": cols, "indexes": idx}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write(path, data):
    # 每列/每索引一行，方便 git diff 看清多了哪条少了哪条
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def diff(expect, actual):
    lines = []
    for key, label in (("columns", "列"), ("indexes", "索引")):
        e, a = set(expect.get(key, [])), set(actual.get(key, []))
        # 以快照为基准：快照有库里没有 = 被杀/被删；库里有快照没有 = 新增了但没更新快照
        for s in sorted(e - a):
            lines.append("-  快照有、库里没有%s: %s" % (label, s))
        for s in sorted(a - e):
            lines.append("+  库里有、快照没有%s: %s" % (label, s))
    return lines


def main():
    ap = argparse.ArgumentParser(description="结构指纹校验：列 + 索引 与快照比对")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", metavar="SNAPSHOT", help="校验快照")
    g.add_argument("--update", metavar="SNAPSHOT", help="重写快照（有意改结构时）")
    args = ap.parse_args()

    db = os.environ.get("DB_NAME", "transport_ci")
    conn = connect()
    try:
        cur = fingerprint(conn, db)
    finally:
        conn.close()

    if args.update:
        write(args.update, cur)
        print("已写入结构快照 %s：%d 列 / %d 索引" % (args.update, len(cur["columns"]), len(cur["indexes"])))
        return 0

    if not os.path.isfile(args.check):
        print("结构快照不存在: %s（先执行 --update）" % args.check)
        return 1
    exp = load(args.check)
    lines = diff(exp, cur)
    if lines:
        print("结构指纹不一致（仓库快照 vs 实际建库），共 %d 处：" % len(lines))
        for s in lines[:40]:
            print("  " + s)
        print("  … 有意改结构请随迁移一起更新快照：python ci/schema_fingerprint.py --update db/schema.snapshot.json")
        return 1
    print("结构指纹一致：%d 列 / %d 索引（与 %s 相同）"
          % (len(cur["columns"]), len(cur["indexes"]), os.path.basename(args.check)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
