# -*- coding: utf-8 -*-
"""冷链跨境物流系统 接口自动化配置（沿用 jkzdh 架构）"""
import os

# 允许用环境变量覆盖：本地 CI 会另起独立端口/独立库跑，避免与开发实例争用
BASE_URL = os.getenv("BASE_URL", "http://localhost:8084")

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")

# 用例数据（YAML 事实源，一批一个文件：data/cases/批A~批F.yml）
# 2026-12-29 从 data/测试数据.xlsx 迁来：xlsx 是二进制，git diff 不可读。
CASES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "cases")
WORKSHEET = os.getenv("WORKSHEET", "批D_全量API")   # 可切：批A_权限与会话 / 批B / 批C / 批D / 批E

# 测试账号（演示环境种子账号，口令与 db/03-基线数据/seed_baseline.sql 一致）
# 仅演示/测试环境使用；生产环境必须重置。换环境用环境变量覆盖，不改默认值。
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "admin123")
USERS = {
    "admin":      {"username": os.getenv("DEMO_ADMIN_USER", "admin"),      "password": DEMO_PASSWORD},
    "dispatcher": {"username": os.getenv("DEMO_DISPATCHER_USER", "dispatcher1"), "password": DEMO_PASSWORD},
    "viewer":     {"username": os.getenv("DEMO_VIEWER_USER", "viewer1"),   "password": DEMO_PASSWORD},
}

# 本地 MySQL（默认 transport_db）。CI 用环境变量指向隔离库 transport_ci，
# 库口令一律环境变量注入，仓库内不留明文。
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "transport_db")
