# -*- coding: utf-8 -*-
"""H5 多角色专项 39 条自动化执行（对应 test-cases.xlsx「H5多角色专项」sheet）

执行方式：接口自动化（requests.Session 角色会话），数据自建自清。
产出：逐条 PASS/FAIL/QUALIFY（行为确认）清单 + 汇总。
"""
import os
import time

import pymysql
import requests
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.config import (  # 演示环境账号口令，与种子数据同源
    DEMO_PASSWORD, BASE_URL,
    DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME,
)

# 地址与库名一律读配置：CI 用环境变量指向隔离库，写死会打到开发库 transport_db
BASE = BASE_URL
DB = dict(host=DB_HOST, port=DB_PORT, user=DB_USER,
          password=DB_PASSWORD, database=DB_NAME, autocommit=True)
results = []


def record(cid, title, ok, detail=""):
    status = "PASS" if ok else "FAIL"
    results.append((cid, status, title, detail))
    print(f"[{status}] {cid} {title}" + (f"  | {detail}" if detail else ""))


def qualify(cid, title, detail):
    results.append((cid, "QUALIFY", title, detail))
    print(f"[QUALIFY] {cid} {title}  | {detail}")


class H5:
    """H5 角色会话"""

    def __init__(self, role, username, password):
        self.s = requests.Session()
        self.role = role
        r = self.s.post(f"{BASE}/m/auth/login",
                        json={"roleType": role, "username": username, "password": password})
        self.login_code = r.json()["code"]

    def get(self, path, **kw):
        url = path if path.startswith("http") else BASE + path
        return self.s.get(url, **kw)

    def post(self, path, **kw):
        url = path if path.startswith("http") else BASE + path
        return self.s.post(url, **kw)

    def logout(self):
        return self.s.post(f"{BASE}/m/auth/logout")


def admin_api():
    s = requests.Session()
    r = s.post(f"{BASE}/api/login", json={"username": "admin", "password": DEMO_PASSWORD})
    assert r.json()["code"] == 200
    return s


def q(sql, args=None):
    conn = pymysql.connect(**DB)
    cur = conn.cursor()
    cur.execute(sql, args or ())
    rows = cur.fetchall()
    conn.close()
    return rows


def x(sql, args=None):
    conn = pymysql.connect(**DB)
    cur = conn.cursor()
    cur.execute(sql, args or ())
    conn.commit()
    n = cur.rowcount
    conn.close()
    return n


TS = lambda: int(time.time() * 1000) % 10**9  # noqa: E731

# ================= H5-AUTH 统一登录（7） =================
def auth_tests():
    s = requests.Session()
    r = s.post(f"{BASE}/m/auth/login",
               json={"roleType": "customer", "username": "cuser", "password": DEMO_PASSWORD}).json()
    me = s.get(f"{BASE}/m/auth/me").json()
    record("H5-AUTH-001", "四角色登录成功(customer样本)", r["code"] == 200 and me.get("data", {}).get("role") == "customer",
           f"role={me.get('data', {}).get('role')}")

    r2 = requests.Session().post(f"{BASE}/m/auth/login",
                                 json={"roleType": "driver", "username": "cuser", "password": DEMO_PASSWORD}).json()
    record("H5-AUTH-002", "角色错配登录应拒", r2["code"] == 400, f"code={r2['code']}")

    r3 = requests.Session().post(f"{BASE}/m/auth/login",
                                 json={"roleType": "driver", "username": "driver1", "password": "wrong"}).json()
    record("H5-AUTH-003", "错误密码登录应拒", r3["code"] == 400, f"code={r3['code']}")

    # 禁用账号：临时置 driver8 account_status=2
    x("UPDATE driver SET account_status=2 WHERE id=8")
    r4 = requests.Session().post(f"{BASE}/m/auth/login",
                                 json={"roleType": "driver", "username": "driver8", "password": "driver123"}).json()
    x("UPDATE driver SET account_status=1 WHERE id=8")
    record("H5-AUTH-004", "禁用账号登录应拒(403)", r4["code"] == 403, f"code={r4['code']} msg={r4['msg']}")

    r5 = requests.get(f"{BASE}/m/driver/tasks")
    record("H5-AUTH-005", "未登录访问角色接口应拒", r5.status_code == 401, f"http={r5.status_code}")

    s6 = requests.Session()
    s6.post(f"{BASE}/m/auth/login", json={"roleType": "driver", "username": "driver1", "password": "driver123"})
    s6.post(f"{BASE}/m/auth/logout")
    r6 = s6.get(f"{BASE}/m/driver/tasks")
    record("H5-AUTH-006", "登出后访问角色接口应拒", r6.status_code == 401, f"http={r6.status_code}")

    r7 = requests.Session().post(f"{BASE}/m/auth/login", json={"roleType": "driver"}).json()
    record("H5-AUTH-007", "缺参登录应400", r7["code"] == 400, f"code={r7['code']} msg={r7['msg']}")


# ================= H5-DRV 司机端（14） =================
def driver_tests():
    ts = TS()
    d1 = H5("driver", "driver1", "driver123")
    d2 = H5("driver", "driver8", "driver123")

    # 自建两条待出发任务：driver1（状态机全链）、driver8（越权目标）
    admin = admin_api()
    t1, t2 = f"TH-H5A{ts}", f"TH-H5B{ts}"
    ra = admin.post(f"{BASE}/vehicle/add", json={"plateNo": t1, "vehicleType": "冷藏车", "maxLoad": 10,
                                                 "tempMin": -5, "tempMax": 10, "vehicleStatus": 0, "driverId": 1})
    if ra.json()["code"] != 200:
        x("UPDATE driver SET vehicle_plate=NULL WHERE vehicle_plate=%s", (t1,))
        x("DELETE FROM vehicle WHERE plate_no=%s", (t1,))
        raise AssertionError(f"前置建车失败 {ra.text[:80]}")
    v1 = q("SELECT id FROM vehicle WHERE plate_no=%s", (t1,))[0][0]
    # driver8（黄志强）基线已绑滇A-88888：复用该车，不建新车
    v2 = q("SELECT id FROM vehicle WHERE plate_no='滇A-88888'")[0][0]
    rt = q("SELECT MIN(id) FROM transport_route")[0][0]
    rd1 = admin.post(f"{BASE}/task/add", json={
        "taskNo": f"TKH5{ts}", "routeId": rt, "vehicleId": v1, "driverId": 1,
        "cargoType": "H5测货", "requireTemp": 4,
        "planStartTime": "2026-11-20T00:00:00", "planEndTime": "2026-11-21T00:00:00", "taskStatus": 0}).json()
    rd2 = admin.post(f"{BASE}/task/add", json={
        "taskNo": f"TKH5B{ts}", "routeId": rt, "vehicleId": v2, "driverId": 8,
        "cargoType": "H5测货", "requireTemp": 4,
        "planStartTime": "2026-11-20T00:00:00", "planEndTime": "2026-11-21T00:00:00", "taskStatus": 0}).json()
    assert rd1["code"] == 200 and rd2["code"] == 200, f"前置建任务失败 {rd1} {rd2}"
    try:
        tid1 = q("SELECT id FROM transport_task WHERE vehicle_id=%s AND driver_id=1 AND task_status=0 ORDER BY id DESC LIMIT 1", (v1,))[0][0]
        tid2 = q("SELECT id FROM transport_task WHERE vehicle_id=%s AND driver_id=8 AND task_status=0 ORDER BY id DESC LIMIT 1", (v2,))[0][0]
        tn1 = q("SELECT task_no FROM transport_task WHERE id=%s", (tid1,))[0][0]
        tn2 = q("SELECT task_no FROM transport_task WHERE id=%s", (tid2,))[0][0]
        # 001 数据边界
        tasks = d1.get(f"{BASE}/m/driver/tasks").json()["data"]
        others = [t for t in tasks if t["id"] == tid2]
        record("H5-DRV-001", "我的任务列表只含自己的任务", len(tasks) > 0 and not others,
               f"driver1列表{len(tasks)}条，含他人任务={bool(others)}")

        # 002 状态过滤
        done = d1.get(f"{BASE}/m/driver/tasks", params={"taskStatus": 2}).json()["data"]
        record("H5-DRV-002", "按状态过滤任务", all(t["taskStatus"] == 2 for t in done) and len(done) > 0,
               f"运输中过滤{len(done)}条")

        # 003 详情
        det = d1.get(f"{BASE}/m/driver/task/{tid1}").json()
        record("H5-DRV-003", "任务详情可见", det["code"] == 200 and bool(det["data"]["taskNo"]))

        # 012 垂直越权：driver8(会话d2)操作driver1的任务
        rc = d2.post(f"{BASE}/m/driver/task/{tid1}/depart")
        record("H5-DRV-012", "垂直越权：司机A depart 司机B任务应拒",
               rc.status_code == 403 or rc.json().get("code") == 403, f"http={rc.status_code}")

        # 013 垂直越权：查详情
        rd = d2.get(f"{BASE}/m/driver/task/{tid1}")
        record("H5-DRV-013", "垂直越权：查他人任务详情应拒",
               rd.status_code == 403 or rd.json().get("code") == 403, f"http={rd.status_code}")

        # 006 未出发直接到达应拒
        r6 = d1.post(f"{BASE}/m/driver/task/{tid1}/arrive")
        record("H5-DRV-006", "未出发直接到达应拒", r6.json()["code"] == 400, f"code={r6.json()['code']}")

        # 004 出发确认（联动）
        r4 = d1.post(f"{BASE}/m/driver/task/{tid1}/depart")
        st = q("SELECT task_status FROM transport_task WHERE id=%s", (tid1,))[0][0]
        rec_cnt = q("SELECT COUNT(*) FROM temperature WHERE task_id=%s", (tn1,))[0][0]
        record("H5-DRV-004", "出发确认：状态0→1+自动首条温控",
               r4.json()["code"] == 200 and st == 1 and rec_cnt >= 1,
               f"状态={st} 首条温控={rec_cnt}条")

        # 010 未出发报温控（用 driver8 的待出发任务）
        r10 = d2.post(f"{BASE}/m/driver/temperature",
                      json={"taskId": tid2, "currentTemp": 4.0, "location": "H5"})
        record("H5-DRV-010", "未出发任务报温控应拒(定性)", r10.json()["code"] == 400,
               f"code={r10.json()['code']} msg={r10.json()['msg']}")

        # 008 正常温控上报
        r8 = d1.post(f"{BASE}/m/driver/temperature", json={"taskId": tid1, "currentTemp": 4.0, "location": "H5途中"})
        ab8 = r8.json().get("data", {})
        record("H5-DRV-008", "温控上报正常入库", r8.json()["code"] == 200 and ab8.get("abnormal") is False,
               f"recordId={ab8.get('recordId')}")

        # 009 越界温控→自动异常单
        exc_before = q("SELECT COUNT(*) FROM transport_exception WHERE task_id=%s", (tid1,))[0][0]
        r9 = d1.post(f"{BASE}/m/driver/temperature", json={"taskId": tid1, "currentTemp": 99.0, "location": "H5越界"})
        exc_after = q("SELECT COUNT(*) FROM transport_exception WHERE task_id=%s", (tid1,))[0][0]
        ab9 = r9.json().get("data", {})
        record("H5-DRV-009", "温控越界自动生成异常单",
               r9.json()["code"] == 200 and ab9.get("abnormal") is True and exc_after > exc_before,
               f"异常单 {exc_before}→{exc_after}")

        # 011 异常上报
        r11 = d1.post(f"{BASE}/m/driver/exception",
                      json={"taskId": tid1, "exceptionType": "车辆故障", "exceptionDesc": "H5自动化测试上报"})
        record("H5-DRV-011", "异常上报入库", r11.json()["code"] == 200, f"code={r11.json()['code']}")

        # 014 缺必填字段（定性）
        r14 = d1.post(f"{BASE}/m/driver/temperature", json={"currentTemp": 4.0})
        record("H5-DRV-014", "缺taskId上报定性", r14.json()["code"] == 400, f"code={r14.json()['code']}")

        # 005 到达确认（订单联动——自建任务无订单，验证状态+温控链+文案）
        r5 = d1.post(f"{BASE}/m/driver/task/{tid1}/arrive")
        st5 = q("SELECT task_status FROM transport_task WHERE id=%s", (tid1,))[0][0]
        # BUG-148：本任务 order_no 为空、不存在订单，文案不得称「订单已自动签收」（且 BUG-146 后已不自动签收）
        msg5 = r5.json().get("msg", "")
        record("H5-DRV-005", "到达确认：任务1→2，无订单文案不得称已签收(BUG-148)",
               r5.json()["code"] == 200 and st5 == 2 and bool(msg5) and "签收" not in msg5,
               f"状态={st5} 文案={msg5}")

        # 007 到达后再出发应拒
        r7 = d1.post(f"{BASE}/m/driver/task/{tid1}/depart")
        record("H5-DRV-007", "到达后再出发应拒", r7.json()["code"] == 400, f"code={r7.json()['code']}")
    finally:
        # 清理：联动子表后删任务、删车（driver 账号保留）
        x("DELETE FROM temperature WHERE task_id=%s", (tn1,))
        x("DELETE FROM temperature WHERE task_id=%s", (tn2,))
        x("DELETE FROM transport_exception WHERE task_id IN (%s,%s)", (tid1, tid2))
        x("DELETE FROM transport_task WHERE id IN (%s,%s)", (tid1, tid2))
        x("DELETE FROM vehicle WHERE id=%s", (v1,))


# ================= H5-SUP 供应商端（7） =================
def supplier_tests():
    sp = H5("supplier", "supplier1", "supplier123")
    admin = admin_api()

    # 001 商品数据边界
    goods = sp.get(f"{BASE}/m/supplier/goods").json()["data"]
    others = [g for g in goods if g.get("supplierId") not in (None, 1)]
    record("H5-SUP-001", "我的商品列表只含自己的", len(goods) > 0 and not others,
           f"列表{len(goods)}件，含他人商品={bool(others)}")

    # 002 下架后 C 端不可见（自建商品）
    ts = TS()
    ra = admin.post(f"{BASE}/goods/add", json={
        "goodsNo": f"E-SG{ts}", "goodsName": "H5下架测试商品", "goodsCategory": "冷冻",
        "supplierId": 1, "standardTemp": 4, "standardHumidity": 70, "shelfLife": 7,
        "unit": "吨", "price": 100, "status": 1})
    assert ra.json()["code"] == 200, f"建商品失败 {ra.text[:100]}"
    gid = q("SELECT id FROM goods WHERE goods_no=%s", (f"E-SG{ts}",))[0][0]
    try:
        vis0 = any(g["id"] == gid for g in requests.get(f"{BASE}/c/goods/list").json()["data"])
        off = sp.post(f"{BASE}/m/supplier/goods/{gid}/status", json={"status": 0})
        vis1 = any(g["id"] == gid for g in requests.get(f"{BASE}/c/goods/list").json()["data"])
        record("H5-SUP-002", "商品下架后C端不可见",
               off.json()["code"] == 200 and vis0 and not vis1, f"下架前可见={vis0} 下架后可见={vis1}")

        # 003 重新上架恢复
        on = sp.post(f"{BASE}/m/supplier/goods/{gid}/status", json={"status": 1})
        vis2 = any(g["id"] == gid for g in requests.get(f"{BASE}/c/goods/list").json()["data"])
        record("H5-SUP-003", "重新上架恢复可见", on.json()["code"] == 200 and vis2, f"恢复后可见={vis2}")

        # 006 越权改他人商品状态
        other_g = q("SELECT id FROM goods WHERE supplier_id<>1 AND status IS NOT NULL LIMIT 1")
        if other_g:
            r6 = sp.post(f"{BASE}/m/supplier/goods/{other_g[0][0]}/status", json={"status": 0})
            record("H5-SUP-006", "越权改他人商品状态应拒",
                   r6.status_code == 403 or r6.json().get("code") in (403, 400), f"code={r6.json().get('code')}")
        else:
            qualify("H5-SUP-006", "越权改他人商品状态应拒", "库中无其他供应商商品，改用接口层定性：跳过")
    finally:
        x("DELETE FROM goods WHERE id=%s", (gid,))

    # 004 订单过滤
    orders = sp.get(f"{BASE}/m/supplier/orders").json()["data"]
    bad = [o for o in orders if o.get("supplierId") not in (None, 1)]
    record("H5-SUP-004", "收到的订单按supplier_id过滤", not bad, f"订单{len(orders)}条，越界={bool(bad)}")

    # 005 越权查他人订单详情
    other_o = q("SELECT id FROM purchase_order WHERE supplier_id<>1 LIMIT 1")
    if other_o:
        r5 = sp.get(f"{BASE}/m/supplier/order/{other_o[0][0]}")
        record("H5-SUP-005", "越权查他人订单详情应拒",
               r5.status_code == 403 or r5.json().get("code") == 403, f"code={r5.json().get('code')}")
    else:
        qualify("H5-SUP-005", "越权查他人订单详情应拒", "库中无其他供应商订单，定性跳过")

    # 007 结算视图
    r7 = sp.get(f"{BASE}/m/supplier/summary").json()
    record("H5-SUP-007", "结算视图可访问", r7["code"] == 200, f"code={r7['code']} keys={list(r7.get('data', {}).keys())[:4]}")


# ================= H5-CUS 通关端（4） =================
def customs_tests():
    cs = H5("customs", "admin", DEMO_PASSWORD)  # 复用 sys_user
    # 001 列表+过滤
    all_d = cs.get(f"{BASE}/m/customs/declarations").json()["data"]
    p0 = cs.get(f"{BASE}/m/customs/declarations", params={"customsStatus": 0}).json()["data"]
    record("H5-CUS-001", "报关单列表+状态过滤",
           len(all_d) > 0 and all(d.get("customsStatus") == 0 for d in p0),
           f"全量{len(all_d)} 待报关{len(p0)}")
    # 002 状态推进 0→1→2（自建报关单）
    ts = TS()
    po = f"E-CUS-PO-{ts}"
    ra = admin_api().post(f"{BASE}/customs/add", json={
        "orderNo": po, "cargoName": "H5通关测试", "origin": "泰国", "weight": 1, "value": 100, "port": "友谊关"})
    assert ra.json()["code"] == 200, f"建报关单失败 {ra.text[:100]}"
    did = q("SELECT id FROM customs_declaration WHERE order_no=%s", (po,))[0][0]
    try:
        r1 = cs.post(f"{BASE}/m/customs/declaration/{did}/status", json={"customsStatus": 1})
        r2 = cs.post(f"{BASE}/m/customs/declaration/{did}/status", json={"customsStatus": 2})
        st = q("SELECT customs_status FROM customs_declaration WHERE id=%s", (did,))[0][0]
        record("H5-CUS-002", "状态推进0→1→2", r1.json()["code"] == 200 and r2.json()["code"] == 200 and st == 2,
               f"终态={st}")
        # 003 非法跳变（已完成再推进）
        r3 = cs.post(f"{BASE}/m/customs/declaration/{did}/status", json={"customsStatus": 1})
        record("H5-CUS-003", "放行后再推进应拒(定性)", r3.json()["code"] == 400, f"code={r3.json()['code']} msg={r3.json()['msg']}")
    finally:
        x("DELETE FROM customs_declaration WHERE id=%s", (did,))
    # 004 非通关角色调通关接口
    drv = H5("driver", "driver1", "driver123")
    r4 = drv.get(f"{BASE}/m/customs/declarations")
    record("H5-CUS-004", "非通关角色调通关接口应拒",
           r4.status_code in (401, 403) or r4.json().get("code") in (401, 403), f"http={r4.status_code}")


# ================= H5-WH 看板（2） =================
def warehouse_tests():
    r1 = requests.get(f"{BASE}/m/warehouse/board")
    record("H5-WH-001", "免登录只读看板可访问", r1.status_code == 200 and r1.json()["code"] == 200,
           f"http={r1.status_code}")
    r2 = requests.get(f"{BASE}/task/list")
    board = r1.json().get("data", {})
    record("H5-WH-002", "看板数据结构完整(定性)", isinstance(board, dict) and len(board) > 0,
           f"keys={list(board.keys())[:5]}")


# ================= H5-CROSS 交叉越权（5） =================
def cross_tests():
    drv = H5("driver", "driver1", "driver123")
    sup = H5("supplier", "supplier1", "supplier123")
    cus = H5("customer", "cuser", DEMO_PASSWORD)

    r1 = sup.get(f"{BASE}/m/driver/tasks")
    record("H5-CROSS-001", "供应商调司机接口应拒",
           r1.status_code in (401, 403), f"http={r1.status_code}")
    r2 = drv.get(f"{BASE}/m/supplier/goods")
    record("H5-CROSS-002", "司机调供应商接口应拒",
           r2.status_code in (401, 403), f"http={r2.status_code}")
    r3 = cus.get(f"{BASE}/m/driver/tasks")
    record("H5-CROSS-003", "客户调司机接口应拒",
           r3.status_code in (401, 403), f"http={r3.status_code}")
    # 004 B端会话调H5接口
    b = requests.Session()
    b.post(f"{BASE}/api/login", json={"username": "admin", "password": DEMO_PASSWORD})
    r4 = b.get(f"{BASE}/m/driver/tasks")
    record("H5-CROSS-004", "B端会话调H5角色接口(定性)", r4.status_code in (401, 403), f"http={r4.status_code}")
    # 005 H5会话调B端写接口
    r5 = drv.post(f"{BASE}/vehicle/add", json={"plateNo": "TH-H5X", "vehicleType": "冷藏车"})
    record("H5-CROSS-005", "H5会话调B端写接口应拒(定性)",
           r5.status_code in (401, 403) or r5.json().get("code") in (401, 403), f"http={r5.status_code}")


def cleanup_stale():
    """清扫上轮异常中断留下的 H5 自建数据（车/绑定/任务），保证幂等重跑"""
    x("DELETE FROM transport_task WHERE vehicle_id IN (SELECT id FROM vehicle WHERE plate_no LIKE 'TH-H5%%')")
    x("UPDATE driver SET vehicle_plate=NULL WHERE vehicle_plate LIKE 'TH-H5%%'")
    x("DELETE FROM vehicle WHERE plate_no LIKE 'TH-H5%%'")
    x("DELETE FROM transport_task WHERE task_no LIKE 'TKH5%%'")


if __name__ == "__main__":
    cleanup_stale()
    auth_tests()
    driver_tests()
    supplier_tests()
    customs_tests()
    warehouse_tests()
    cross_tests()
    p = sum(1 for r in results if r[1] == "PASS")
    f = sum(1 for r in results if r[1] == "FAIL")
    qn = sum(1 for r in results if r[1] == "QUALIFY")
    print(f"\n==== H5多角色专项执行汇总：{p} PASS / {f} FAIL / {qn} QUALIFY（共{len(results)}条） ====")
    for cid, st, title, detail in results:
        if st == "FAIL":
            print(f"  [FAIL明细] {cid} {title}: {detail}")
