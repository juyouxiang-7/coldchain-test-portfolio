# -*- coding: utf-8 -*-
"""HTTP 与 JDBC 通道（沿用 jkzdh，requests.request 语义不变）。"""
import pymysql
import requests
import allure
from config.config import DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
from utils.log_util import get_logger

log = get_logger("send_request")


def _connect():
    return pymysql.connect(
        host=DB_HOST, port=DB_PORT, user=DB_USER,
        password=DB_PASSWORD, database=DB_NAME,
        charset="utf8mb4", autocommit=True,
    )


@allure.step("2.发起请求，得到响应结果")
def send_http_request(**request_data):
    res = requests.request(**request_data)
    log.info(f"响应结果: HTTP {res.status_code} {res.text[:300]}")
    return res


def send_jdbc_query(sql):
    conn = _connect()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql)
            row = cursor.fetchone()
            log.info(f"查询SQL: {sql} -> {row}")
            return row
    finally:
        conn.close()


def send_jdbc_query_all(sql):
    """多行查询：返回 [(v1,), (v2,), ...]，供「数组 ↔ DB 多行」逐项比对使用。

    与 send_jdbc_query 的差别只在 fetchone / fetchall，旧函数行为完全不变。
    为什么需要它：原框架只能取 DB 第一行，所以「接口返回 30 天数组、DB 有 30 行」
    这种口径题根本没法验——只能各验一头，中间是否对齐没人管。
    """
    conn = _connect()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall()
            log.info(f"查询SQL(多行): {sql} -> {len(rows)} 行")
            return rows
    finally:
        conn.close()


def send_jdbc_execute(sqls):
    if isinstance(sqls, str):
        sqls = [sqls]
    conn = _connect()
    affected = []
    try:
        with conn.cursor() as cursor:
            for sql in sqls:
                n = cursor.execute(sql)
                affected.append(n)
                log.info(f"执行SQL: {sql} -> 影响 {n} 行")
        return affected
    except Exception as e:
        log.error(f"批量SQL执行失败：{e}")
        raise
    finally:
        conn.close()
