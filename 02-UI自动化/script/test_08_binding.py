# -*- coding: utf-8 -*-
"""test_08_binding 双向绑定 UI 套件（8 条）

缺陷最集中区域（BUG-53/57/62/64 四次），专项回归：
- 被测操作走 UI（Selenium），数据准备/清理走 API，断言走 DB（双向字段一致性）
- 对应 REL 矩阵双向绑定 8 条（BIND_CASES）
"""
import os
import time

import pymysql
import pytest
import requests

from config import BASE_URL, LOGIN_PASSWORD
from page.bk_driver_page import DriverPage
from page.bk_vehicle_page import VehiclePage

DB = dict(host="localhost", user="root", password=os.getenv("DB_PASSWORD", ""),
          database=os.getenv("DB_NAME", "transport_db"), charset="utf8mb4")


class Api:
    """数据准备/清理走 API（快、幂等），被测行为走 UI"""

    def __init__(self):
        self.s = requests.Session()
        r = self.s.post(BASE_URL + "api/login",
                        json={"username": "admin", "password": LOGIN_PASSWORD})
        assert r.json()["code"] == 200, "API 登录失败"

    def add_driver(self, name, status="active"):
        ts = int(time.time() * 1000)
        lic, phone = f"UI8-{ts}", "136" + str(ts)[-8:]
        r = self.s.post(BASE_URL + "driver/add", json={
            "driverName": name, "phone": phone, "licenseNo": lic,
            "licenseType": "B2", "age": 30, "drivingYears": 5,
            "nationality": "中国", "status": status})
        assert r.json()["code"] == 200, f"建司机失败: {r.text[:120]}"
        conn = pymysql.connect(**DB)
        cur = conn.cursor()
        cur.execute("SELECT id FROM driver WHERE license_no=%s", (lic,))
        did = cur.fetchone()[0]
        conn.close()
        return did, phone

    def add_vehicle(self, plate):
        r = self.s.post(BASE_URL + "vehicle/add", json={
            "plateNo": plate, "vehicleType": "冷藏车", "maxLoad": 10,
            "tempMin": -18, "tempMax": 8, "vehicleStatus": 0})
        assert r.json()["code"] == 200, f"建车失败: {r.text[:120]}"
        return plate

    def delete_vehicle(self, plate):
        conn = pymysql.connect(**DB)
        cur = conn.cursor()
        cur.execute("SELECT id FROM vehicle WHERE plate_no=%s", (plate,))
        row = cur.fetchone()
        conn.close()
        if row:
            self.s.delete(BASE_URL + f"vehicle/{row[0]}")

    def delete_driver(self, did):
        self.s.delete(BASE_URL + f"driver/{did}")


@pytest.fixture(scope="function")
def api():
    return Api()


@pytest.fixture(scope="function")
def db():
    # autocommit 必须 True：默认 False 时 REPEATABLE READ 快照会跨过 UI 操作时刻，
    # 断言读到旧值（05 假失败的根因）
    conn = pymysql.connect(**DB, autocommit=True)
    cur = conn.cursor()
    yield cur
    conn.close()


def driver_plate(cur, did):
    cur.execute("SELECT vehicle_plate FROM driver WHERE id=%s", (did,))
    return cur.fetchone()[0]


def vehicle_driver_id(cur, plate):
    cur.execute("SELECT driver_id FROM vehicle WHERE plate_no=%s", (plate,))
    return cur.fetchone()[0]


def dp(base_url, driver):
    return DriverPage(driver).goto(base_url)


def vp(base_url, driver):
    return VehiclePage(driver).goto(base_url)


def driver_edit_bind(p, row_text, vehicle_option):
    """driver 页：按行文本定位→编辑→绑车下拉选择→确认"""
    p.open_edit_modal(row_text)
    p.choose_vehicle(vehicle_option)
    p.confirm_update()
    time.sleep(1)


# ================== 8 条用例 ==================

def test_08_01_司机页绑车_双向一致(bk_login, api, db):
    """司机页编辑弹窗绑车 → driver.vehicle_plate 与 vehicle.driver_id 一致"""
    ts = int(time.time() * 1000)
    name, plate = f"UI绑A{ts}", f"TH-UI{ts % 10**9}"
    did, phone = api.add_driver(name)
    api.add_vehicle(plate)
    try:
        p = dp(BASE_URL, bk_login.driver)
        driver_edit_bind(p, name, f"{plate} (冷藏车) — 可用")
        assert driver_plate(db, did) == plate, "司机侧车牌未写入"
        assert vehicle_driver_id(db, plate) == did, "车辆侧 driver_id 未同步"
    finally:
        api.delete_vehicle(plate)
        api.delete_driver(did)


def test_08_02_车辆页绑司机_双向一致(bk_login, api, db):
    """车辆页绑定司机弹窗 → 两处字段一致（BUG-62 新入口）"""
    ts = int(time.time() * 1000)
    name, plate = f"UI绑B{ts}", f"TH-UB{ts % 10**9}"
    did, phone = api.add_driver(name)
    api.add_vehicle(plate)
    try:
        p = vp(BASE_URL, bk_login.driver)
        p.open_bind_modal(plate)
        p.choose_driver(f"{name} — {phone}")
        p.confirm_bind()
        time.sleep(1)
        assert driver_plate(db, did) == plate, "司机侧车牌未写入"
        assert vehicle_driver_id(db, plate) == did, "车辆侧 driver_id 未同步"
    finally:
        api.delete_vehicle(plate)
        api.delete_driver(did)


def test_08_03_司机页换绑_三处全对(bk_login, api, db):
    """换绑：旧车 driver_id 置空 + 新车 driver_id 写入 + 司机 plate 更新"""
    ts = int(time.time() * 1000)
    name = f"UI换A{ts}"
    plate1, plate2 = f"TH-C1{ts % 10**9}", f"TH-C2{ts % 10**9}"
    did, _ = api.add_driver(name)
    api.add_vehicle(plate1)
    api.add_vehicle(plate2)
    try:
        p = dp(BASE_URL, bk_login.driver)
        driver_edit_bind(p, name, f"{plate1} (冷藏车) — 可用")
        time.sleep(0.5)
        driver_edit_bind(p, name, f"{plate2} (冷藏车) — 可用")
        assert driver_plate(db, did) == plate2, "司机侧未更新到新车"
        assert vehicle_driver_id(db, plate2) == did, "新车未绑定"
        assert vehicle_driver_id(db, plate1) is None, "旧车 driver_id 未置空"
    finally:
        api.delete_vehicle(plate1)
        api.delete_vehicle(plate2)
        api.delete_driver(did)


def test_08_04_车辆页换绑_三处全对(bk_login, api, db):
    """车辆页换绑司机：旧司机 plate 置空 + 新司机 plate 写入 + 车辆 driver_id 更新"""
    ts = int(time.time() * 1000)
    name1, name2 = f"UI旧S{ts}", f"UI新S{ts}"
    plate = f"TH-D4{ts % 10**9}"
    did1, ph1 = api.add_driver(name1)
    did2, ph2 = api.add_driver(name2)
    api.add_vehicle(plate)
    try:
        p = vp(BASE_URL, bk_login.driver)
        p.open_bind_modal(plate)
        p.choose_driver(f"{name1} — {ph1}")
        p.confirm_bind()
        time.sleep(1)
        p.open_bind_modal(plate)
        p.choose_driver(f"{name2} — {ph2}")
        p.confirm_bind()
        time.sleep(1)
        assert vehicle_driver_id(db, plate) == did2, "车辆侧未更新到新司机"
        assert driver_plate(db, did2) == plate, "新司机未写入车牌"
        assert driver_plate(db, did1) is None, "旧司机车牌未置空"
    finally:
        api.delete_vehicle(plate)
        api.delete_driver(did1)
        api.delete_driver(did2)


def test_08_05_司机页解绑_车辆侧置空(bk_login, api, db):
    """司机页编辑弹窗选「未分配」→ vehicle.driver_id 置 NULL（BUG-64 解绑方向）"""
    ts = int(time.time() * 1000)
    name, plate = f"UI解S{ts}", f"TH-E5{ts % 10**9}"
    did, _ = api.add_driver(name)
    # API 建绑定关系（vehicle/add 带 driverId，双向同步服务写两侧）
    r = api.s.post(BASE_URL + "vehicle/add", json={
        "plateNo": plate, "vehicleType": "冷藏车", "maxLoad": 10,
        "tempMin": -18, "tempMax": 8, "vehicleStatus": 0, "driverId": did})
    assert r.json()["code"] == 200, r.text[:120]
    try:
        assert vehicle_driver_id(db, plate) == did, "前置绑定未建立"
        p = dp(BASE_URL, bk_login.driver)
        driver_edit_bind(p, name, "未分配")
        assert driver_plate(db, did) is None, "司机侧车牌未置空"
        assert vehicle_driver_id(db, plate) is None, "车辆侧 driver_id 未置空"
    finally:
        api.delete_vehicle(plate)
        api.delete_driver(did)


def test_08_06_车辆页解绑_司机侧置空(bk_login, api, db):
    """车辆页绑定弹窗选「不绑定（解绑当前司机）」→ driver.vehicle_plate 置 NULL"""
    ts = int(time.time() * 1000)
    name, plate = f"UI解V{ts}", f"TH-E6{ts % 10**9}"
    did, _ = api.add_driver(name)
    r = api.s.post(BASE_URL + "vehicle/add", json={
        "plateNo": plate, "vehicleType": "冷藏车", "maxLoad": 10,
        "tempMin": -18, "tempMax": 8, "vehicleStatus": 0, "driverId": did})
    assert r.json()["code"] == 200, r.text[:120]
    try:
        p = vp(BASE_URL, bk_login.driver)
        p.open_bind_modal(plate)
        p.choose_driver("不绑定（解绑当前司机）")
        p.confirm_bind()
        time.sleep(1)
        assert driver_plate(db, did) is None, "司机侧车牌未置空"
        assert vehicle_driver_id(db, plate) is None, "车辆侧 driver_id 未置空"
    finally:
        api.delete_vehicle(plate)
        api.delete_driver(did)


def test_08_07_候选过滤_非在职司机不出现(bk_login, api, db):
    """BUG-59 同源延伸：车辆页绑定候选仅列未绑车司机；
    rest 状态空闲司机若出现在候选，选它提交会被后端拒——候选与校验必须同源"""
    ts = int(time.time() * 1000)
    name_rest, name_ok = f"UI休息{ts}", f"UI在职{ts}"
    plate = f"TH-E7{ts % 10**9}"
    did_rest, ph_rest = api.add_driver(name_rest, status="rest")
    did_ok, ph_ok = api.add_driver(name_ok)
    api.add_vehicle(plate)
    try:
        p = vp(BASE_URL, bk_login.driver)
        p.open_bind_modal(plate)
        opts = p.driver_options()
        assert not any(name_rest in o for o in opts), \
            f"rest 状态空闲司机出现在绑定候选（候选与后端校验不同源）: {opts}"
        assert any(name_ok in o for o in opts), f"在职空闲司机应在候选中: {opts}"
    finally:
        api.delete_vehicle(plate)
        api.delete_driver(did_rest)
        api.delete_driver(did_ok)


def test_08_08_占用判断同源_可用标签与绑定结果一致(bk_login, api, db):
    """BUG-59：司机页绑车下拉「可用」标签 = 后端占用口径。
    真空闲车显示「可用」且实际绑定成功；占用中车辆显示「已占用: 司机名」、
    运输中显示「不可绑」——只要不是「可用」即与后端拒绑口径一致"""
    ts = int(time.time() * 1000)
    name, plate_free, plate_busy = f"UI同源{ts}", f"TH-F8{ts % 10**9}", f"TH-B8{ts % 10**9}"
    did, _ = api.add_driver(name)
    api.add_vehicle(plate_free)
    # 占用车：绑了另一个司机
    other, _ = api.add_driver(f"UI占{ts}")
    r = api.s.post(BASE_URL + "vehicle/add", json={
        "plateNo": plate_busy, "vehicleType": "冷藏车", "maxLoad": 10,
        "tempMin": -18, "tempMax": 8, "vehicleStatus": 0, "driverId": other})
    assert r.json()["code"] == 200, r.text[:120]
    try:
        p = dp(BASE_URL, bk_login.driver)
        p.open_edit_modal(name)
        opts = p.vehicle_options()
        free_line = [o for o in opts if plate_free in o]
        busy_line = [o for o in opts if plate_busy in o]
        assert free_line and "可用" in free_line[0], f"空闲车应显示可用: {opts}"
        assert busy_line and "可用" not in busy_line[0], \
            f"占用中车辆不应显示可用（应显示已占用/不可绑）: {opts}"
        p.choose_vehicle(f"{plate_free} (冷藏车) — 可用")
        p.confirm_update()
        time.sleep(1)
        assert vehicle_driver_id(db, plate_free) == did, "「可用」车辆实际绑定失败（标签与后端不同源）"
    finally:
        api.delete_vehicle(plate_free)
        api.delete_vehicle(plate_busy)
        api.delete_driver(did)
        api.delete_driver(other)
