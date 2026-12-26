# -*- coding: utf-8 -*-
"""pytest 公共装置：数据库连接统一由 fixture 提供，不在模块顶层连库。

为什么要有这个文件
------------------
pytest 收集用例时会先 import 整个 test_*.py。如果模块顶层写了
pymysql.connect()，那么在没配 DB_PASSWORD（或数据库没起）的机器上，
整轮收集会直接中断（collection error）——不是"跳过"，是"一个环境问题
拖垮所有无关用例"。

正确做法：连接放在 fixture 里，用到时候才建；建不起来就 skip，
并告诉人怎么配，而不是把整轮跑挂掉。

用法（新写的 pytest 用例，参数里声明 db_conn 即可）
--------------------------------------------------
    def test_order_count(db_conn):
        with db_conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM purchase_order")
            assert cur.fetchone()[0] >= 0

已有的两个历史脚本（test_behavior_confirm.py / test_h5_multirole.py）
没有 test_ 函数，是"手工调查脚本"，它们改用模块内的惰性连接 db()，
同样做到 import 阶段不连库，见各自文件里的 db() 说明。
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.config import (  # noqa: E402
    DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME,
)


@pytest.fixture(scope="session")
def db_conn():
    """会话级数据库连接（autocommit）。连不上就 skip，不中断收集。"""
    if not DB_PASSWORD:
        pytest.skip("未设置 DB_PASSWORD 环境变量，跳过依赖数据库的用例。"
                    "设置方法：Git Bash 里执行 export DB_PASSWORD='你的口令'")

    pymysql = pytest.importorskip("pymysql", reason="未安装 pymysql，跳过依赖数据库的用例")
    try:
        conn = pymysql.connect(
            host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD,
            database=DB_NAME, autocommit=True, connect_timeout=5,
        )
    except Exception as e:  # 连不上是环境问题，不是用例失败
        pytest.skip("连不上数据库 %s@%s:%s/%s —— %s" % (DB_USER, DB_HOST, DB_PORT, DB_NAME, e))

    yield conn
    conn.close()
