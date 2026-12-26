import uuid

from pages.backend import TaskPage, TemperaturePage

from utils import queries as Q
from utils.seed import (cleanup_task_cascade, insert_pw_task,
                        insert_pw_temperature)

def test_temp_out_of_range_creates_exception(admin_page):
    remark = f"PW-TEMP-{uuid.uuid4().hex[:8]}"
    try:
        TaskPage(admin_page).open().create_task(remark)
        task = Q.task_brief_by_remark(remark)
        assert task, "任务未落库"
        task_id, task_no = task["id"], task["task_no"]

        tp = TemperaturePage(admin_page).open()
        tp.add_record(task_id, temp=-10.0, humidity=85.0, remark="PW冒烟-越界")

        tp.expect_has_abnormal()
        rec = Q.temperature_status_by_task_id(task_no)
        assert rec and rec["status"] == 0, f"温度记录应判异常(0): {rec}"
        exc = Q.latest_exception_type_handle_raw(task_id)
        assert exc, "温度越界未自动生成运输异常"
        assert exc["exception_type"] == "温度异常" and exc["handle_status"] == 0, \
            f"异常单字段不符: {exc}"
        notice = Q.notice_id_by_task_id(task_id)
        assert notice, "越界未生成告警通知"
    finally:
        cleanup_task_cascade(remark)

def test_temperature_stat_cards_match_db(admin_page):
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-{suffix}"
    remark = f"PW-TSTAT-{suffix}"
    try:
        insert_pw_task(task_no, task_status=1, remark=remark)
        insert_pw_temperature(task_no, "曼谷冷链中心", 4.0, status=1,
                              plate="PW-ST-01", minutes_ago=30)
        insert_pw_temperature(task_no, "磨憨口岸", 5.0, status=1,
                              plate="PW-ST-01", minutes_ago=20)
        insert_pw_temperature(task_no, "昆明冷库", 30.0, status=0,
                              plate="PW-ST-01", minutes_ago=10)
        db = {r["status"]: r["c"] for r in Q.temperature_status_counts(task_no)}
        assert db.get(1, 0) == 2 and db.get(0, 0) == 1, f"DB 分布前置不符: {db}"

        tp = TemperaturePage(admin_page).open().filter_task(task_no)
        tp.expect_stats(db.get(1, 0), db.get(0, 0))
        assert tp.stats() == (2, 1), f"统计卡与 DB 不符: {tp.stats()} vs {db}"
    finally:
        cleanup_task_cascade(remark)

def test_temperature_stat_range_switching(admin_page):
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-{suffix}"
    remark = f"PW-TRNG-{suffix}"
    try:
        insert_pw_task(task_no, task_status=1, remark=remark)
        insert_pw_temperature(task_no, "曼谷冷链中心", 4.0, status=1,
                              plate="PW-SR-01", minutes_ago=0)
        insert_pw_temperature(task_no, "磨憨口岸", 5.0, status=1,
                              plate="PW-SR-01", minutes_ago=60 * 24 * 5)
        total = Q.count_temperature_by_task_id(task_no)["c"]
        today = Q.count_today_temperatures(task_no)["c"]
        assert total == 2 and today < total, f"时间窗口前置不符: total={total} today={today}"

        tp = TemperaturePage(admin_page).open().filter_task(task_no)
        tp.expect_stats(total, 0)
        tp.set_range("1")
        tp.expect_stats(today, 0)
        tp.set_range("7")
        tp.expect_stats(total, 0)
        tp.set_range("")
        tp.expect_stats(total, 0)
    finally:
        cleanup_task_cascade(remark)
