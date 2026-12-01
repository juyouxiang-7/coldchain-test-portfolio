import logging
import os
from logging.handlers import TimedRotatingFileHandler
from config.config import LOG_DIR

os.makedirs(LOG_DIR, exist_ok=True)

# 日志格式
_format = logging.Formatter(
    "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

# 控制台输出
_console = logging.StreamHandler()
_console.setFormatter(_format)

# 文件输出（按天滚动，保留30天）
_file = TimedRotatingFileHandler(
    os.path.join(LOG_DIR, "api_test.log"),
    when="midnight",
    interval=1,
    backupCount=30,
    encoding="utf-8"
)
_file.setFormatter(_format)

# 根 logger
logger = logging.getLogger("api_test")
logger.setLevel(logging.INFO)
logger.addHandler(_console)
logger.addHandler(_file)
logger.propagate = False


def get_logger(name=None):
    """其他模块调用这个拿 logger"""
    return logging.getLogger(f"api_test.{name}" if name else "api_test")
