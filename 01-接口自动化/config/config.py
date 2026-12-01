# -*- coding: utf-8 -*-
"""冷链跨境物流系统 接口自动化配置（沿用 jkzdh 架构）"""
import os

# 允许用环境变量覆盖：本地 CI 会另起独立端口/独立库跑，避免与开发实例争用
BASE_URL = os.getenv("BASE_URL", "http://localhost:8084")

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")

# 用例数据（jkzdh 列格式，由 convert_cases.py 从 03-测试用例/用例库_654条.xlsx 生成）
WORKBOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "测试数据.xlsx")
WORKSHEET = os.getenv("WORKSHEET", "批D_全量API")   # 可切：批A_权限与会话 / 批B / 批C / 批D / 批E

# 测试账号（种子数据，密码统一 123456）
USERS = {
    "admin":      {"username": "admin",      "password": "123456"},
    "dispatcher": {"username": "dispatcher1", "password": "123456"},
    "viewer":     {"username": "viewer1",     "password": "123456"},
}

# 本地 MySQL（默认 transport_db）。CI 用环境变量指向隔离库 transport_ci，
# 库口令一律环境变量注入，仓库内不留明文。
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "transport_db")
