"""Playwright 工程配置：全部可由环境变量覆盖。

优先级：进程环境变量 > 工程根 `.env` > 本地兜底值。
运行前至少保证 `DB_PASSWORD` 可取到（见 README「环境变量」）。
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _load_dotenv(path: Path) -> None:
    """极简 .env 加载器：KEY=VALUE，# 开头为注释；不覆盖已存在的环境变量。"""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_dotenv(ROOT / ".env")

BASE_URL = os.getenv("BASE_URL", "http://localhost:8084").rstrip("/")

LOGIN_USERNAME = os.getenv("LOGIN_USERNAME", "admin")
LOGIN_PASSWORD = os.getenv("LOGIN_PASSWORD", "admin123")
VIEWER_USERNAME = os.getenv("VIEWER_USERNAME", "viewer1")
VIEWER_PASSWORD = os.getenv("VIEWER_PASSWORD", LOGIN_PASSWORD)
DRIVER_USERNAME = os.getenv("DRIVER_USERNAME", "driver1")
DRIVER_PASSWORD = os.getenv("DRIVER_PASSWORD", "driver123")
SUPPLIER_USERNAME = os.getenv("SUPPLIER_USERNAME", "supplier1")
SUPPLIER_PASSWORD = os.getenv("SUPPLIER_PASSWORD", "supplier123")

AUTH_DIR = ROOT / ".auth"
REPORTS_DIR = Path(os.getenv("REPORTS_DIR", str(ROOT / "reports")))
ARTIFACTS_DIR = REPORTS_DIR / "artifacts"
TEST_RESULTS_DIR = ROOT / "test-results"


def _db_password() -> str:
    pw = os.getenv("DB_PASSWORD")
    if pw:
        return pw
    for cand in (ROOT / ".db_password", ROOT.parent / ".db_password"):
        if cand.is_file():
            return cand.read_text(encoding="utf-8-sig").strip()
    return ""


DB_CFG = dict(
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "root"),
    password=_db_password(),
    database=os.getenv("DB_NAME", "transport_db"),
    charset="utf8mb4",
    autocommit=True,
)
