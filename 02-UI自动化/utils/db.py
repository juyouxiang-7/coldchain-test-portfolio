import time

import pymysql

from config import DB_CFG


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


def wait_for(sql, args=None, timeout=10, interval=0.2):
    """轮询直到 SQL 返回非空行；超时抛断言（用于等待异步写入/接口联动落库）"""
    end = time.time() + timeout
    while time.time() < end:
        row = q1(sql, args)
        if row:
            return row
        time.sleep(interval)
    raise AssertionError(f"等待落库超时({timeout}s): {sql}")
