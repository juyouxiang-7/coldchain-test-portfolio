# -*- coding: utf-8 -*-
"""H5（m/ 目录）UI 自动化共享基建：API 会话、DB 访问、UI-SEED 造数与清理

约定（与既有 48 条套件口径一致）：
  1. 数据正确性断言一律 DB 勾稽，toast/文案只作辅助证据
  2. 造数统一 UISEED 前缀，finally 清理，跑完回基线
  3. 造数时间用当前时刻（超时关单定时器 15 分钟阈值，不可用过期时间）
  4. 登录失败类用例放套件最后并用专用账号，避免污染锁定计数
"""
import os
import json
import time

import pymysql
import requests
from config import BASE, LOGIN_USERNAME, LOGIN_PASSWORD


def _db_password():
    """数据库口令来源：环境变量 → 本地口令文件 → 空串。

    为什么加文件兜底（2026-12-12）：
      pytest 与应用是两个进程，环境变量必须各传一次。这个项目一个月内因此
      翻了三次车，症状都是 1045 Access denied，但括号里能区分：
        using password: NO  → 变量没传到进程（PyCharm 运行配置没填）
        using password: YES → 传到了但值不对（多半把引号/空格一起填进去了）
      两种都和用例逻辑无关，却会让整片用例红在 seed_task 第一行。
      本地口令文件不入库（见 .gitignore），PyCharm 点绿箭头、命令行、CI 三种
      跑法都不用再手工维护环境变量。
    """
    pw = os.getenv("DB_PASSWORD")
    if pw:
        return pw
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 02-UI自动化/
    for cand in (os.path.join(here, ".db_password"),
                 os.path.join(os.path.dirname(here), ".db_password")):
        if os.path.isfile(cand):
            # utf-8-sig：记事本存的文件带 BOM，不去掉会让口令首字符多一个 \ufeff
            with open(cand, encoding="utf-8-sig") as f:
                return f.readline().strip()
    return ""


DB_CFG = dict(host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3306")),
              user=os.getenv("DB_USER", "root"), password=_db_password(),
              database=os.getenv("DB_NAME", "transport_db"), charset="utf8mb4", autocommit=True)

# H5 角色账号
DRIVER1 = ("driver1", "driver123")
SUPPLIER1 = ("supplier1", "supplier123")
CUSTOMS_ADMIN = (LOGIN_USERNAME, LOGIN_PASSWORD)  # 通关角色复用 admin（锁定域共用 sys: 前缀，慎用于锁定用例）

SEED_TAG = "UISEED-H5-%d" % (int(time.time() * 1000) % 100000000)

# C 端常驻账号
CUSER = ("cuser", LOGIN_PASSWORD)


# ================= DB =================
def q(sql, args=None):
    conn = pymysql.connect(**DB_CFG)
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            return cur.fetchall()
    finally:
        conn.close()


def q1(sql, args=None):
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql, args=None):
    conn = pymysql.connect(**DB_CFG)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.rowcount
    finally:
        conn.close()


# ================= API 会话 =================
def api_login(path, body):
    s = requests.Session()
    r = s.post(BASE + path, json=body, timeout=10)
    assert r.status_code == 200 and r.json().get("code") == 200, \
        "登录失败 %s -> HTTP %s %s" % (path, r.status_code, r.text[:120])
    return s


def login_admin():
    return api_login("/api/login", {"username": CUSTOMS_ADMIN[0], "password": CUSTOMS_ADMIN[1]})


def login_driver():
    return api_login("/m/auth/login", {"roleType": "driver", "username": DRIVER1[0],
                                       "password": DRIVER1[1]})


def login_supplier():
    return api_login("/m/auth/login", {"roleType": "supplier", "username": SUPPLIER1[0],
                                       "password": SUPPLIER1[1]})


def login_customer(username, password):
    return api_login("/c/login", {"username": username, "password": password})


# ================= 客户账号（一次性注册/清理，cuser 凭据已失效不复用） =================
def register_customer():
    """注册一次性 UI-SEED 客户并返回 (username, password, session)"""
    name = "uiseedc%d" % (int(time.time() * 1000) % 100000000)
    pwd = "uiseed123"
    s = requests.Session()
    r = s.post(BASE + "/c/register",
               json={"username": name, "password": pwd, "nickname": "UI种子客户"}, timeout=10)
    assert r.json().get("code") == 200, "客户注册失败: %s" % r.text[:120]
    s2 = login_customer(name, pwd)
    return name, pwd, s2


def cleanup_customer(username):
    """删除客户及其订单（子表先删；订单删除后需自行恢复扣减的库存，见 restore_goods_stock）"""
    ex("delete from trace_record where task_no in (select task_no from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from temperature where task_id in (select task_no from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from transport_exception where task_id in (select id from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from transport_notice where task_id in (select id from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from driver_message where task_id in (select id from transport_task "
       "where order_no in (select order_no from purchase_order where customer_id="
       "(select id from customer where username=%s)))", (username,))
    ex("delete from transport_task where order_no in (select order_no from purchase_order "
       "where customer_id=(select id from customer where username=%s))", (username,))
    ex("delete from purchase_order_item where order_no in (select order_no from purchase_order "
       "where customer_id=(select id from customer where username=%s))", (username,))
    ex("delete from purchase_order where customer_id=(select id from customer where username=%s)",
       (username,))
    ex("delete from customer where username=%s", (username,))


# ================= 任务造数（司机端 C/D 套件） =================
def seed_task(cargo_suffix="牛奶", driver_id=None, vehicle_id=None, status=None,
              remark_suffix="", order_no=None):
    """建任务并可选置状态，返回任务行 dict（含 id/task_no）"""
    admin = login_admin()
    d = driver_id or q1("select id from driver where username='driver1'")["id"]
    v = vehicle_id or q1("select id from vehicle where temp_min is not null and temp_max is not null limit 1")["id"]
    route = q1("select id from transport_route limit 1")["id"]
    tag = "%s-T-%s" % (SEED_TAG, remark_suffix)
    r = admin.post(BASE + "/task/add", json={
        "routeId": route, "vehicleId": v, "driverId": d,
        "cargoType": "%s%s" % (SEED_TAG, cargo_suffix), "requireTemp": 4,
        "planStartTime": "2026-11-25T08:00:00", "planEndTime": "2026-11-26T08:00:00",
        # orderNo 必须传 null 而不是 ""：前端 task.html 提交的是 `form.orderNo || null`，
        # 后端 transitionTask 完成门禁用 `orderNo != null` 判「有无关联订单」（BUG-145），
        # 空串会被当成「订单存在」→ 到 1→2 时抛「订单无报关单」，与真实前端契约背离。
        "remark": tag, "orderNo": order_no or None}, timeout=10)
    task = q1("select * from transport_task where remark=%s", (tag,))
    assert task, "任务造数失败: %s" % r.text[:120]
    if status is not None:
        ex("update transport_task set task_status=%s where id=%s", (status, task["id"]))
        task["task_status"] = status
    return task


def cleanup_task(task_id, task_no):
    """删除任务及关联子表（温度/异常/通知/消息/监控/轨迹/绑定流水按 plate 清理）"""
    plate = q1("select v.plate_no p from transport_task t left join vehicle v on v.id=t.vehicle_id "
               "where t.id=%s", (task_id,))
    ex("delete from temperature where task_id=%s", (task_no,))
    ex("delete from transport_exception where task_id=%s", (task_id,))
    ex("delete from transport_notice where task_id=%s", (task_id,))
    ex("delete from driver_message where task_id=%s", (task_id,))
    ex("delete from transport_monitor where task_id=%s", (task_id,))
    ex("delete from trace_record where task_no=%s", (task_no,))
    if plate and plate["p"]:
        ex("delete from driver_vehicle_log where vehicle_plate=%s and detail like %s",
           (plate["p"], "%" + task_no + "%"))
    ex("delete from transport_task where id=%s", (task_id,))


def seed_driver_message(task_id, title, content, unread=True, count=1):
    """为 driver1 造消息（C8 红点），返回消息 id 列表。
    ⚠️ is_read 口径：0=未读（前端 m.isRead===0 显示红点），1=已读"""
    d = q1("select id from driver where username='driver1'")["id"]
    is_read = 0 if unread else 1
    ids = []
    for i in range(count):
        ex("insert into driver_message (driver_id, task_id, title, content, is_read, create_time) "
           "values (%s, %s, %s, %s, %s, now())",
           (d, task_id, "%s%d" % (title, i + 1), content, is_read))
        ids.append(q1("select max(id) i from driver_message where driver_id=%s", (d,))["i"])
    return ids


def cleanup_driver_message(msg_ids):
    for i in msg_ids:
        ex("delete from driver_message where id=%s", (i,))


# ================= 温度上报（D 套件造溯源数据） =================
def driver_report_temp(s, task_id, temp, humidity=None, location="种子站点", minutes_ago=0):
    """以 driver 会话上报温度（recordTime 回退 minutes_ago 分钟，规避 V17 同秒幂等键）"""
    from datetime import datetime, timedelta
    body = {"taskId": task_id, "currentTemp": temp, "location": location,
            "remark": "UISEED上报",
            "recordTime": (datetime.now() - timedelta(minutes=minutes_ago))
            .strftime("%Y-%m-%d %H:%M:%S")}
    if humidity is not None:
        body["currentHumidity"] = humidity
    return s.post(BASE + "/m/driver/temperature", json=body, timeout=10)


# ================= 商品库存恢复（B 套件下单扣库存） =================
def restore_goods_stock(goods_id, qty):
    ex("update goods set stock = stock + %s where id=%s", (int(qty), goods_id))
