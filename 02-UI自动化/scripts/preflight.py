"""运行前环境自检：被测服务、数据库、管理员登录。

用法：python scripts/preflight.py
退出码：0 全部通过；1 任一项失败（会逐项打印 PASS/FAIL，口令不回显）。
"""
import sys

import requests

sys.path.insert(0, ".")
from config import BASE_URL, DB_CFG, LOGIN_PASSWORD, LOGIN_USERNAME  # noqa: E402
from utils.db import q1  # noqa: E402


def check(label, fn):
    try:
        detail = fn()
        print(f"[PASS] {label}" + (f" :: {detail}" if detail else ""))
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] {label} :: {exc}")
        return False


def _service():
    r = requests.get(BASE_URL + "/login.html", timeout=10)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    return BASE_URL


def _db():
    if not DB_CFG.get("password"):
        raise RuntimeError("DB_PASSWORD 未设置（环境变量 / .env / .db_password）")
    row = q1("select database() db, version() v, count(*) c "
             "from information_schema.tables where table_schema=database()")
    if not row or not row.get("c"):
        raise RuntimeError(f"连接成功但表数量异常: {row}")
    return f"{DB_CFG['host']}:{DB_CFG['port']}/{row['db']} tables={row['c']}"


def _admin_login():
    r = requests.post(BASE_URL + "/api/login",
                      json={"username": LOGIN_USERNAME, "password": LOGIN_PASSWORD}, timeout=10)
    body = r.json()
    if body.get("code") != 200:
        raise RuntimeError(f"code={body.get('code')} msg={body.get('msg')}")
    return f"user={LOGIN_USERNAME}"


def main():
    ok = all([
        check("被测服务可达", _service),
        check("数据库可达", _db),
        check("管理员登录", _admin_login),
    ])
    print("PREFLIGHT:", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
