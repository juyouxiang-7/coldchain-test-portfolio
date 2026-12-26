#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
最小冒烟测试集（12 检查点）—— 部署后 5 分钟内判定系统可测
用法：python _自动化/04-用例执行/smoke_test.py [base_url]
默认 base_url = http://localhost:8084
前置：应用已启动，transport_db 已初始化（种子账号 admin/<ADMIN_PASSWORD>——与 transport_db.sql 中 BCrypt 对应口令一致）

仅用 Python 标准库，无第三方依赖。
"""

import os as _os
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
import json
import sys
import urllib.request
import urllib.error
import http.cookiejar

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8084"
USERNAME = sys.argv[2] if len(sys.argv) > 2 else "admin"
PASSWORD = sys.argv[3] if len(sys.argv) > 3 else _ADMIN

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
# 禁止自动跟随重定向，以便断言 302/401 行为


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener_noredirect = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(jar), NoRedirect())

results = []


def request(path, method="GET", data=None, follow_redirect=False):
    url = BASE + path
    req = urllib.request.Request(url, method=method)
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        req.add_header("Content-Type", "application/json")
    opener_used = opener if follow_redirect else opener_noredirect
    try:
        resp = opener_used.open(req, body, timeout=10)
        return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except Exception as e:
        return -1, {}, str(e).encode()


def check(cp, desc, ok, detail=""):
    mark = "PASS" if ok else "FAIL"
    results.append((cp, desc, mark, detail))
    print("[%s] CP%-2s %s  %s" % (mark, cp, desc, detail))


def try_json(raw):
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


# ---- 未登录阶段 ----
status, headers, raw = request("/login.html")
check(1, "静态登录页可达", status == 200, "HTTP %s" % status)

status, headers, raw = request("/driver/list")
body = try_json(raw)
check(2, "未登录 GET /driver/list -> 401 JSON", status == 401 and body and body.get("code") == 401,
      "HTTP %s code=%s" % (status, body.get("code") if body else "-"))

status, headers, raw = request("/trace/query?taskNo=SMOKE")
body = try_json(raw)
check(3, "未登录 GET /trace/query -> 401 JSON（白名单修复回归）", status == 401 and body and body.get("code") == 401,
      "HTTP %s code=%s" % (status, body.get("code") if body else "-"))

# ---- 登录阶段 ----
status, headers, raw = request("/api/login", "POST", {"username": USERNAME, "password": PASSWORD})
body = try_json(raw)
check(4, "正确凭证登录成功", status == 200 and body and body.get("code") == 200,
      "HTTP %s code=%s" % (status, body.get("code") if body else "-"))
login_ok = body and body.get("code") == 200

status, headers, raw = request("/api/login", "POST", {"username": USERNAME, "password": "wrong-pass"})
body = try_json(raw)
check(5, "错误凭证登录被拒", body and body.get("code") != 200,
      "code=%s" % (body.get("code") if body else "-"))

# ---- 登录后主链路 ----
if login_ok:
    status, headers, raw = request("/driver/list")
    body = try_json(raw)
    check(6, "登录后 GET /driver/list", status == 200 and body and body.get("code") == 200,
          "HTTP %s" % status)

    status, headers, raw = request("/task/list")
    body = try_json(raw)
    check(7, "登录后 GET /task/list", status == 200 and body and body.get("code") == 200,
          "HTTP %s" % status)

    status, headers, raw = request("/stat/all")
    body = try_json(raw)
    check(8, "登录后 GET /stat/all 统计可用", status == 200 and body and body.get("code") == 200,
          "HTTP %s" % status)

    # CP9 建任务（走 API 显式带全字段，绕过 UI 历史缺陷；用完即删，不污染数据）
    status, headers, raw = request("/route/list")
    routes = (try_json(raw) or {}).get("data") or []
    status, headers, raw = request("/vehicle/list")
    vehicles = (try_json(raw) or {}).get("data") or []
    status, headers, raw = request("/driver/list")
    drivers_raw = try_json(raw)
    drivers = drivers_raw.get("data") if isinstance(drivers_raw, dict) else drivers_raw or []
    if routes and vehicles and drivers:
        payload = {
            "routeId": routes[0]["id"], "vehicleId": vehicles[0]["id"],
            "driverId": drivers[0]["id"], "cargoType": "SMOKE-TEST",
            "requireTemp": 4, "planStartTime": "2030-01-01T00:00:00",
            "planEndTime": "2030-01-02T00:00:00",  # taskStatus 不传，服务端默认 0 待出发（BUG-37 修复后行为）
        }
        status, headers, raw = request("/task/add", "POST", payload)
        body = try_json(raw)
        check(9, "API 建任务（全字段）成功", body and body.get("code") == 200,
              "code=%s msg=%s" % (body.get("code"), body.get("msg")) if body else raw[:80])
        if body and body.get("code") == 200:
            status, headers, raw = request("/task/list")
            tasks = (try_json(raw) or {}).get("data") or []
            smoke = [t for t in tasks if t.get("cargoType") == "SMOKE-TEST"]
            if smoke:
                request("/task/%s" % smoke[0]["id"], "DELETE")
            check(9.1, "建出的任务可查且已清理", bool(smoke), "")
    else:
        check(9, "API 建任务（全字段）成功", False, "缺路线/车辆/司机种子数据，跳过")

    status, headers, raw = request("/trace/query?taskNo=SMOKE")
    check(10, "登录后 GET /trace/query 可达", status == 200, "HTTP %s" % status)

    status, headers, raw = request("/task.html")
    s2, _, _ = request("/index.html")
    s3, _, _ = request("/user.html")
    check(11, "核心静态页可达(task/index/user)", status == 200 and s2 == 200 and s3 == 200,
          "%s/%s/%s" % (status, s2, s3))

    # 登出后旧会话应失效（登出修复回归）
    request("/api/logout", "POST")
    status, headers, raw = request("/task/list")
    body = try_json(raw)
    check(12, "登出后旧会话访问 /task/list -> 401", status == 401 or (body and body.get("code") == 401),
          "HTTP %s" % status)
else:
    for cp, desc in [(6, "登录后 GET /driver/list"), (7, "登录后 GET /task/list"),
                     (8, "登录后 GET /stat/all"), (9, "API 建任务"), (10, "GET /trace/query"),
                     (11, "核心静态页可达"), (12, "登出后 401")]:
        check(cp, desc, False, "登录失败跳过")

core = [r for r in results if r[0] in (1, 2, 4, 5, 6, 7, 8, 11)]
core_fail = [r for r in core if r[2] == "FAIL"]
print("-" * 60)
print("核心 8 项：%d/%d 通过" % (len(core) - len(core_fail), len(core)))
print("全部检查点：%d/%d 通过" % (len([r for r in results if r[2] == "PASS"]), len(results)))
sys.exit(0 if not core_fail else 1)
