# -*- coding: utf-8 -*-
"""并发确认回归（BUG-161）· 脚本模式

背景：原「报关单号 = CD + 秒级时间戳 + 3 位随机数」在并发确认订单时撞唯一键
（压测 5 线程 × 60s 2/425 次，code=409 整单回滚）。修复后单号 = 前缀 + 毫秒 + 4 位序列。
本脚本在接口层复验：同一时刻并发确认多张订单，不得出现 409/500，且落库一致。

前提（脚本自检，不满足直接 [SKIP] 退出 0）：
  1) 服务可访问（BASE_URL，默认 http://localhost:8084；本机验证用 8086）
  2) DB_PASSWORD 已设（DB_NAME 可覆盖，本机验证用 transport_perf）
  3) 自动派车资源充足：启用路线≥1、温控覆盖 4.0℃ 的闲置车辆≥2、在岗司机≥2（中国籍≥2）
数据纪律：
  - 本脚本只插入 order_no 前缀 CNF<时间戳>R<轮次>- 的订单（order_status=0 / payment_status=1 + 1 条明细）
  - 跑完（含失败）按前缀精确清理 customs_declaration / transport_task / purchase_order_item / purchase_order
判定：
  - [PASS] 每轮：全部请求 code=200；该轮订单 status=1、task、declaration 数量一致且单号无重复
  - [FAIL] 出现 409/500、数量不一致、单号重复

运行：D:\\python\\python.exe testcases/test_confirm_concurrent.py
环境变量：CONFIRM_CONCURRENCY（每轮并发数，默认 80）、CONFIRM_ROUNDS（默认 2）
失败复现力：旧实现在 k 个同秒并发下撞号概率 ≈ 1-exp(-k(k-1)/2000)（k=80 约 96%/轮，2 轮 99.8%）。
"""
import os
import sys
import threading
import time

import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config.config import (  # noqa: E402
    BASE_URL, USERS,
    DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME,
)

BASE = BASE_URL.rstrip("/")
CONCURRENCY = int(os.getenv("CONFIRM_CONCURRENCY", "80"))
ROUNDS = int(os.getenv("CONFIRM_ROUNDS", "2"))
REQUIRED_TEMP = 4.0  # goods_id=1 金枕头榴莲标准温度
PREFIX = "CNF%s" % time.strftime("%m%d%H%M%S")

DB = dict(host=DB_HOST, port=DB_PORT, user=DB_USER,
          password=DB_PASSWORD, database=DB_NAME, autocommit=True)


def connect_db():
    if not DB["password"]:
        raise RuntimeError("未设置 DB_PASSWORD 环境变量，无法连接数据库 %s@%s/%s"
                           % (DB["user"], DB["host"], DB["database"]))
    import pymysql
    return pymysql.connect(**DB)


def resources_ok(cur):
    """派车资源自检：返回 (ok, 明细dict, 缺失原因list)。口径同 AutoDispatchServiceImpl。"""
    cur.execute("SELECT COUNT(*) FROM transport_route WHERE route_status = 1")
    routes = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM vehicle WHERE vehicle_status = 0 "
                "AND (temp_min IS NULL OR temp_min <= %s) AND (temp_max IS NULL OR temp_max >= %s)",
                (REQUIRED_TEMP, REQUIRED_TEMP))
    vehicles = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM driver WHERE TRIM(status) IN ('active','1')")
    drivers = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM driver WHERE TRIM(status) IN ('active','1') AND nationality = '中国'")
    cn_drivers = cur.fetchone()[0]
    detail = dict(routes=routes, vehicles=vehicles, drivers=drivers, cn_drivers=cn_drivers)
    missing = []
    if routes < 1:
        missing.append("无启用中的运输路线（transport_route.route_status=1）")
    if vehicles < 2:
        missing.append("温控覆盖 %.1f℃ 的闲置车辆不足 2 台（当前 %d）" % (REQUIRED_TEMP, vehicles))
    if drivers < 2 or cn_drivers < 2:
        missing.append("在岗司机/中国籍司机不足（当前 %d / %d，需各≥2）" % (drivers, cn_drivers))
    return (not missing), detail, missing


def login_admin():
    """登录 admin，返回 Cookie 头（并发线程共享同一个已登录会话）。"""
    u = USERS["admin"]
    s = requests.Session()
    r = s.post("%s/api/login" % BASE, json={"username": u["username"], "password": u["password"]}, timeout=15)
    body = r.json()
    if body.get("code") != 200:
        raise RuntimeError("admin 登录失败: HTTP %s %s" % (r.status_code, body))
    return "; ".join("%s=%s" % (k, v) for k, v in s.cookies.get_dict().items())


def seed_round(cur, order_nos):
    """造一轮订单：status=0、payment_status=1、带 1 条明细（goods_id=1）。"""
    orders = [(no, 1, 1, 160.00, "CNY", 0, "BUG-161 并发确认回归", 1) for no in order_nos]
    cur.executemany(
        "INSERT INTO purchase_order "
        "(order_no, supplier_id, warehouse_id, total_amount, currency, order_status, order_time, remark, payment_status, pay_time) "
        "VALUES (%s, %s, %s, %s, %s, %s, NOW(), %s, %s, NOW())", orders)
    items = [(no, 1, 10.00, 16.00, 160.00) for no in order_nos]
    cur.executemany(
        "INSERT INTO purchase_order_item (order_no, goods_id, goods_num, unit_price, subtotal) "
        "VALUES (%s, %s, %s, %s, %s)", items)
    cur.execute("SELECT order_no, id FROM purchase_order WHERE order_no IN (%s)"
                % ",".join(["%s"] * len(order_nos)), order_nos)
    return dict(cur.fetchall())


def confirm_one(cookie_header, order_id):
    """单条确认：PUT /purchase/update {"id":..,"orderStatus":1}；返回 (http, code, msg)。"""
    s = requests.Session()
    try:
        r = s.put("%s/purchase/update" % BASE,
                  json={"id": order_id, "orderStatus": 1},
                  headers={"Cookie": cookie_header}, timeout=60)
        try:
            body = r.json()
        except Exception:
            body = {}
        return r.status_code, body.get("code"), str(body.get("msg", ""))[:120]
    except Exception as e:  # 超时/连接断开也要落记录，不能吞掉
        return -1, -1, "%s: %s" % (type(e).__name__, e)


def cleanup(cur):
    like = PREFIX + "%"
    n = {}
    for t in ("customs_declaration", "transport_task", "purchase_order_item", "purchase_order"):
        cur.execute("DELETE FROM %s WHERE order_no LIKE %%s" % t, (like,))
        n[t] = cur.rowcount
    return n


def main():
    if not DB["password"]:
        print("[SKIP] 未设置 DB_PASSWORD，跳过并发确认回归（本用例需要直连数据库造数/核对）")
        return 0
    try:
        conn = connect_db()
    except Exception as e:
        print("[SKIP] 数据库不可用: %s" % e)
        return 0
    cur = conn.cursor()
    try:
        ok, detail, missing = resources_ok(cur)
        if not ok:
            print("[SKIP] 派车资源不满足: %s；当前 %s" % ("；".join(missing), detail))
            return 0
        try:
            cookie = login_admin()
        except Exception as e:
            print("[SKIP] 服务/登录不可用（%s）: %s" % (BASE, e))
            return 0

        print("并发确认回归 BUG-161  并发=%d/轮  轮数=%d  基址=%s  库=%s"
              % (CONCURRENCY, ROUNDS, BASE, DB["database"]))
        fails = 0
        seq = 0
        for rnd in range(1, ROUNDS + 1):
            order_nos = ["%sR%d-%04d" % (PREFIX, rnd, i) for i in range(1, CONCURRENCY + 1)]
            idmap = seed_round(cur, order_nos)  # order_no -> id

            results = [None] * CONCURRENCY
            barrier = threading.Barrier(CONCURRENCY)

            def worker(idx, no):
                oid = idmap[no]
                try:
                    barrier.wait(timeout=30)
                except Exception:
                    barrier.reset()
                results[idx] = (no, confirm_one(cookie, oid))

            threads = [threading.Thread(target=worker, args=(i, no)) for i, no in enumerate(order_nos)]
            t0 = time.time()
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            cost = time.time() - t0

            bad = [(no, http, code, msg) for no, (http, code, msg) in results if code != 200]
            # DB 核对（本轮 order_no）
            ph = ",".join(["%s"] * len(order_nos))

            def scalar(sql):
                cur.execute(sql, order_nos)
                return cur.fetchone()[0]

            c_confirmed = scalar("SELECT COUNT(*) FROM purchase_order WHERE order_no IN (%s) AND order_status = 1" % ph)
            c_task = scalar("SELECT COUNT(*) FROM transport_task WHERE order_no IN (%s)" % ph)
            c_decl = scalar("SELECT COUNT(*) FROM customs_declaration WHERE order_no IN (%s)" % ph)
            d_task = scalar("SELECT COUNT(DISTINCT task_no) FROM transport_task WHERE order_no IN (%s)" % ph)
            d_decl = scalar("SELECT COUNT(DISTINCT declaration_no) FROM customs_declaration WHERE order_no IN (%s)" % ph)
            bad_pay = scalar("SELECT COUNT(*) FROM purchase_order WHERE order_no IN (%s) AND order_status = 1 "
                             "AND payment_status <> 1" % ph)

            reasons = []
            if bad:
                reasons.append("%d 个请求非 200（样例: %s）" % (len(bad), bad[:3]))
            if c_confirmed != CONCURRENCY:
                reasons.append("status=1 订单 %d != %d" % (c_confirmed, CONCURRENCY))
            if c_task != CONCURRENCY:
                reasons.append("transport_task %d != %d" % (c_task, CONCURRENCY))
            if c_decl != CONCURRENCY:
                reasons.append("customs_declaration %d != %d" % (c_decl, CONCURRENCY))
            if d_task != c_task or d_decl != c_decl:
                reasons.append("单号重复（task_no distinct %d/%d, declaration_no distinct %d/%d）"
                               % (d_task, c_task, d_decl, c_decl))
            if bad_pay:
                reasons.append("status=1 且 payment_status<>1 的订单 %d 条" % bad_pay)

            stat = ("订单 %d/%d 确认成功, task %d, declaration %d, 单号去重 %d/%d, 耗时 %.2fs (%.0f 次确认/s)"
                    % (CONCURRENCY - len(bad), CONCURRENCY, c_task, c_decl, d_decl, d_task, cost,
                       CONCURRENCY / cost if cost > 0 else 0))
            if reasons:
                fails += 1
                print("[FAIL] 第 %d 轮: %s；%s" % (rnd, stat, "；".join(reasons)))
            else:
                print("[PASS] 第 %d 轮: %s" % (rnd, stat))
            seq += CONCURRENCY
        if fails:
            print("[FAIL] 并发确认回归未通过（%d/%d 轮有失败）" % (fails, ROUNDS))
            return 1
        print("[PASS] 并发确认回归通过：%d 轮 × %d 并发全部 code=200、落库一致、单号唯一（共 %d 单）"
              % (ROUNDS, CONCURRENCY, seq))
        return 0
    finally:
        try:
            cleaned = cleanup(cur)
            print("清理（前缀 %s*）: %s" % (PREFIX, cleaned))
        except Exception as e:
            print("清理失败（请手工删 %s*）: %s" % (PREFIX, e))
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
