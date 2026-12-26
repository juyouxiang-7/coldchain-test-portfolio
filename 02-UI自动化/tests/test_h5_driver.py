import uuid

from config import (DRIVER_PASSWORD, DRIVER_USERNAME, LOGIN_PASSWORD,
                    LOGIN_USERNAME)
from pages.backend import TaskPage
from pages.h5 import H5DriverPage, H5LoginPage

from pages.api import ApiSession
from utils import queries as Q
from utils.seed import (cleanup_order_chain, cleanup_task_cascade,
                        cleanup_vehicle_by_plate, insert_pw_order, insert_pw_task)
from utils import seed as S

def _task_assigned_to_driver(admin_page, remark):
    TaskPage(admin_page).open().create_task(remark)
    task = Q.task_brief_by_remark(remark)
    assert task, "任务未落库"
    # 任务页「境外司机」下拉不含中国籍司机，改用 DB 把任务指派给 H5 可登录的 driver1
    S.assign_task_to_driver_username(DRIVER_USERNAME, task['id'])
    return task

def _login_driver(h5_page):
    H5LoginPage(h5_page).open().login_staff("司机", DRIVER_USERNAME, DRIVER_PASSWORD,
                                            "driver.html")
    return H5DriverPage(h5_page)

def test_h5_driver_depart_and_arrive(admin_page, h5_page):
    remark = f"PW-DRV-{uuid.uuid4().hex[:8]}"
    try:
        task = _task_assigned_to_driver(admin_page, remark)
        drv = _login_driver(h5_page)
        drv.depart(task["task_no"])
        assert Q.task_status_by_id(task['id'])["s"] == 1, "出发后任务状态应为 1(运输中)"

        drv.arrive(task["task_no"])
        assert Q.task_status_by_id(task['id'])["s"] == 2, "到达后任务状态应为 2(已完成)"
    finally:
        cleanup_task_cascade(remark)

def test_h5_driver_report_temperature_ok(admin_page, h5_page):
    remark = f"PW-DRVT-{uuid.uuid4().hex[:8]}"
    try:
        task = _task_assigned_to_driver(admin_page, remark)
        drv = _login_driver(h5_page)
        drv.depart(task["task_no"])
        drv.report_temperature_ok(task["task_no"], -18.0, humidity=85)

        row = Q.latest_driver_report(task['task_no'])
        assert row, "H5 温控上报未落库"
        assert row["s"] == 1 and float(row["t"]) == -18.0, f"正常温控上报字段不符: {row}"
        assert float(row["h"]) == 85.0, f"湿度未随温控上报落库: {row}"
        excs = Q.count_exception_by_task_id(task['id'])["c"]
        assert excs == 0, f"正常温度不应生成异常单: {excs}"
    finally:
        cleanup_task_cascade(remark)

def test_h5_driver_report_temperature_out_of_range_creates_exception(admin_page, h5_page):
    remark = f"PW-DRVO-{uuid.uuid4().hex[:8]}"
    try:
        task = _task_assigned_to_driver(admin_page, remark)
        drv = _login_driver(h5_page)
        drv.depart(task["task_no"])
        drv.report_temperature_out_of_range(task["task_no"], 30)

        row = Q.latest_driver_report_status(task['task_no'])
        assert row and row["s"] == 0, f"越界温度记录应判异常(0): {row}"
        exc = Q.latest_exception_raw(task['id'])
        assert exc, "越界未自动生成运输异常"
        assert exc["exception_type"] == "温度异常" and exc["handle_status"] == 0, \
            f"异常单字段不符: {exc}"
        notice = Q.notice_id_by_task_id_latest(task['id'])
        assert notice, "越界未生成告警通知"
    finally:
        cleanup_task_cascade(remark)

def test_h5_driver_report_temperature_invalid_blocked(admin_page, h5_page):
    remark = f"PW-DRVI-{uuid.uuid4().hex[:8]}"
    try:
        task = _task_assigned_to_driver(admin_page, remark)
        drv = _login_driver(h5_page)
        drv.depart(task["task_no"])
        before = Q.count_temperature_by_task_id(task['task_no'])["c"]

        drv.submit_temperature_without_value(task["task_no"])
        after = Q.count_temperature_by_task_id(task['task_no'])["c"]
        assert after == before, f"空温度不应产生记录: {before} -> {after}"
    finally:
        cleanup_task_cascade(remark)

def test_depart_auto_registers_first_temperature_and_ensures_declaration():
    """出发联动三件事（TaskFlowServiceImpl.onDepart）：首条温控自动登记 + 订单→运输中 + 报关兜底 + 车辆→在途"""
    suffix = uuid.uuid4().hex[:7].upper()
    plate = f"PWAUTO{suffix[:6]}"
    order_no, task_no, remark = f"PW-AUTO-O-{suffix}", f"PW-AUTO-T-{suffix}", f"PW-AUTO-{suffix}"
    drv_id = Q.driver_id_by_username(DRIVER_USERNAME)["id"]
    vid = None
    try:
        admin = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
        r = admin.post("/vehicle/add", {"plateNo": plate, "vehicleType": "冷藏车",
                                        "tempMin": -25, "tempMax": 10})
        assert r.code == 200, f"造数车辆失败: {r}"
        vid = Q.vehicle_id_by_plate_no(plate)["id"]

        insert_pw_order(order_no, order_status=1, payment_status=1, remark=remark)
        insert_pw_task(task_no, task_status=0, remark=remark, route_id=1,
                       vehicle_id=vid, driver_id=drv_id, require_temp=4.0, order_no=order_no)
        tid = Q.task_id_by_no(task_no)["id"]
        assert not Q.declaration_id_by_order_no(order_no), \
            "前置：出发前不应已有报关单"

        drv = ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)
        r = drv.driver_depart(tid)
        assert r.code == 200, f"出发失败: {r}"

        # ① 首条温控自动登记：温度=任务要求温度 4.0，合格区间 ±2 → [2,6]，判正常，站点带「（出发）」
        rows = Q.temperature_records_full(task_no)
        assert len(rows) == 1, f"出发应自动登记恰 1 条温控: {rows}"
        row = rows[0]
        assert float(row["t"]) == 4.0 and row["s"] == 1, f"首条温控温度/状态不符: {row}"
        assert float(row["mn"]) == 2.0 and float(row["mx"]) == 6.0, f"合格区间应 requireTemp±2: {row}"
        assert row["r"] == "任务出发自动登记" and row["loc"].endswith("（出发）"), f"温控备注/位置不符: {row}"

        # ② 订单联动运输中(2)；③ 报关兜底自动补待报关单；④ 车辆在途(1)
        assert Q.order_status_by_no(order_no)["s"] == 2, "出发后订单应联动为运输中(2)"
        decl = Q.declaration_no_customs_status_by_order_no(order_no)
        assert decl and decl["cs"] == 0, f"出发未兜底生成待报关(0)单: {decl}"
        assert Q.vehicle_status_by_id(vid)["s"] == 1, \
            "出发后车辆应在途(1)"
    finally:
        cleanup_order_chain(order_no, restore_stock=False)
        cleanup_vehicle_by_plate(plate)
