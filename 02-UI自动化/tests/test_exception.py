import uuid
from datetime import datetime, timedelta

import pytest

from config import DRIVER_PASSWORD, DRIVER_USERNAME
from pages.api import ApiSession
from pages.backend import ExceptionPage, TaskPage, TemperaturePage

from utils import queries as Q
from utils.seed import (cleanup_task_cascade, insert_pw_task,
                        insert_pw_temperature)

@pytest.mark.e2e
def test_exception_process_via_ui(admin_page):
    remark = f"PW-EXC-{uuid.uuid4().hex[:8]}"
    try:
        TaskPage(admin_page).open().create_task(remark)
        task = Q.task_brief_by_remark(remark)
        assert task, "任务未落库"
        TemperaturePage(admin_page).open().add_record(task["id"], -10.0, 85.0,
                                                      remark="PW冒烟-异常单")
        exc = Q.exception_id_by_task_id_latest(task['id'])
        assert exc, "越界未生成异常单"

        ep = ExceptionPage(admin_page).open()
        ep.process(exc["id"], "已处理", "PW冒烟-已联系司机降温复测正常")

        db = Q.exception_handle_info(exc['id'])
        assert db["s"] == 2, f"处置状态应为 2(已处理): {db}"
        assert db["h"] == "admin", f"处理人应由服务端注入 admin: {db}"
        assert "降温" in (db["r"] or ""), f"处置结果未落库: {db}"
        ep.expect_badge(exc["id"], "已处理")
    finally:
        cleanup_task_cascade(remark)

def test_exception_dedup_then_realert_after_process(admin_page):
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-{suffix}"
    remark = f"PW-DEDUP-{suffix}"

    def ago(minutes):
        return (datetime.now() - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")

    def temp_exceptions(tid):
        return [e for e in Q.exceptions_by_task(tid)
                if e["exception_type"] == "温度异常"]

    try:
        insert_pw_task(task_no, task_status=1, remark=remark)
        tid = Q.task_id_by_no(task_no)["id"]
        api = ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)

        # ① 未处置时重复越界（隔 1 分钟规避同刻幂等键）→ 去重只保留 1 条异常
        assert api.report_temperature(tid, 30, record_time=ago(3), remark=remark).code == 200
        assert api.report_temperature(tid, 30, record_time=ago(2), remark=remark).code == 200
        first = temp_exceptions(tid)
        assert len(first) == 1, f"未处置重复越界不应新增异常单: {len(first)} 条"
        eid = first[0]["id"]
        assert first[0]["handle_status"] == 0

        # ② UI 处置关闭
        ep = ExceptionPage(admin_page).open()
        ep.process(eid, "已处理", "PW冒烟-去重后已处置")
        assert Q.exception_handle_status_by_id(eid)["s"] == 2

        # ③ 处置后再越界 → 生成新异常单（不同 id、未处理）
        assert api.report_temperature(tid, 30, record_time=ago(1), remark=remark).code == 200
        after = temp_exceptions(tid)
        assert len(after) == 2, f"处置后再越界应新增异常单: {len(after)} 条"
        new_id = after[-1]["id"]
        assert new_id != eid and after[-1]["handle_status"] == 0, \
            f"新异常单字段不符: {after[-1]}"

        ep.open()
        ep.expect_badge(new_id, "未处理")
    finally:
        cleanup_task_cascade(remark)

def test_exception_humidity_shown_separately(admin_page):
    suffix = uuid.uuid4().hex[:8].upper()
    t1_no, t2_no = f"PWT-{suffix}-T", f"PWT-{suffix}-H"
    r1, r2 = f"PW-HUM-T-{suffix}", f"PW-HUM-H-{suffix}"
    try:
        insert_pw_task(t1_no, cargo_type="PW冒烟货", task_status=1, remark=r1)
        insert_pw_task(t2_no, cargo_type="牛奶", task_status=1, remark=r2)
        # t1：仅温度越界（湿度 85 在默认标准 75~95 内）
        insert_pw_temperature(t1_no, "曼谷冷链中心", -10.0, status=0,
                              plate="PW-T1-01", minutes_ago=20, humidity=85)
        # t2：温度正常 4℃、湿度 95 超出牛奶标准 75~90 → 仅湿度异常
        insert_pw_temperature(t2_no, "曼谷冷链中心", 4.0, status=1,
                              plate="PW-T2-01", minutes_ago=10, humidity=95)

        tp = TemperaturePage(admin_page).open()
        tp.filter_task(t1_no)
        tp.open_abnormal_analysis()
        assert tp.mini_stats() == (1, 0, 0), f"t1 应只计 1 条温度异常: {tp.mini_stats()}"
        tp.close_abnormal_analysis()

        tp.filter_task(t2_no)
        tp.open_abnormal_analysis()
        assert tp.mini_stats() == (0, 1, 0), f"t2 应只计 1 条湿度异常: {tp.mini_stats()}"
        tp.close_abnormal_analysis()
    finally:
        cleanup_task_cascade(r1)
        cleanup_task_cascade(r2)
