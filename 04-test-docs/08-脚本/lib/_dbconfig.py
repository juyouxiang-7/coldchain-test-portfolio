# -*- coding: utf-8 -*-
"""统一数据库配置。

所有自动化脚本通过 `from _dbconfig import DB` 取配置，仓库内不落明文口令。
运行前设置环境变量：

    DB_HOST      默认 127.0.0.1
    DB_PORT      默认 3306
    DB_USER      默认 root
    DB_PASSWORD  无默认值（必填）
    DB_NAME      默认 transport_db
"""
import os

DB = dict(
    host=os.getenv('DB_HOST', '127.0.0.1'),
    port=int(os.getenv('DB_PORT', '3306')),
    user=os.getenv('DB_USER', 'root'),
    password=os.getenv('DB_PASSWORD', ''),
    database=os.getenv('DB_NAME', 'transport_db'),
    charset='utf8mb4',
    autocommit=True,
)
