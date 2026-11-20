import json
import logging
import os
import random

import pymysql
import pytest
from pymysql import OperationalError

from config import IMG_PATH, BASE_PATH

# 日志配置：级别改为 INFO，且同时输出控制台和文件
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s"
)
logger = logging.getLogger(__name__)


class Tools:

    # ====================== 通用工具 ======================
    @staticmethod
    def get_random_tel():
        """生成随机手机号，避免用例之间数据污染"""
        return "138" + str(random.randint(10000000, 99999999))

    # ====================== 数据库配置 ======================
    DB_CONFIG = {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_NAME", "transport_db"),
        "charset": "utf8mb4",
    }

    @staticmethod
    def get_db_conn():
        """获取数据库连接"""
        try:
            conn = pymysql.connect(**Tools.DB_CONFIG)
            return conn
        except OperationalError as e:
            logger.error(f"数据库连接失败：{e}")
            return None

    @staticmethod
    def query_one(sql: str, params: tuple = ()):
        """查询单行"""
        conn = Tools.get_db_conn()
        if conn is None:
            return None
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            return cursor.fetchone()
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def query_all(sql: str, params: tuple = ()):
        """查询多行"""
        conn = Tools.get_db_conn()
        if conn is None:
            return None
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def execute(sql: str, params: tuple = ()):
        """执行写操作，失败自动回滚"""
        conn = Tools.get_db_conn()
        if conn is None:
            return None
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            conn.commit()
            return cursor.rowcount
        except Exception as e:
            conn.rollback()
            logger.error(f"SQL执行失败: {e}")
            raise
        finally:
            cursor.close()
            conn.close()

    # ====================== 日志与截图 ======================
    @staticmethod
    def log(msg):
        logger.info(msg)

    @staticmethod
    def takeScreenshot(driver, filename):
        """失败截图"""
        screenshot_file = os.path.join(IMG_PATH, f"{filename}.png")
        driver.get_screenshot_as_file(screenshot_file)
        logger.info(f"截图保存：{screenshot_file}")

    # ====================== JSON 数据驱动 ======================
    @staticmethod
    def read_json(file_path):
        abs_path = os.path.join(BASE_PATH, file_path)
        if not os.path.exists(abs_path):
            logger.error(f"JSON文件不存在：{abs_path}")
            raise FileNotFoundError(f"JSON文件不存在：{abs_path}")
        try:
            with open(abs_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            logger.error(f"JSON格式错误：{abs_path}")
            raise

    @staticmethod
    def get_params(file_path, argnames, title_key="title"):
        """
        读取 JSON 测试数据，转换为 pytest.param 列表
        :param file_path: 相对项目根目录的 json 路径
        :param argnames: 参与参数化的字段名列表或逗号分隔字符串
        :param title_key: 用例 id 字段名，缺失时用 case_序号 兜底
        """
        if isinstance(argnames, str):
            keys = [k.strip() for k in argnames.split(",") if k.strip()]
        else:
            keys = list(argnames)
        if not keys:
            raise ValueError("argnames 不能为空")

        cases = []
        for index, item in enumerate(Tools.read_json(file_path), start=1):
            values = [item.get(k) for k in keys]
            case_id = item.get(title_key, f"case_{index}")
            cases.append(pytest.param(*values, id=case_id))
        return cases