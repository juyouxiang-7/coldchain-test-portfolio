import uuid

from pages.backend import TemperaturePage

from utils import queries as Q
from utils.seed import cleanup_task_cascade, insert_pw_task

def test_temperature_low_temp_remedy_edit_and_delete(admin_page):
    """F：温度页 UI —— 低温越界(-22℃)异常+补救「温度偏低」；改温回合格区重算正常；删除记录"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-LOW-{suffix}"
    remark = f"PW-LOW-{suffix}"
    try:
        insert_pw_task(task_no, cargo_type="PW低温货", task_status=1,
                       remark=remark, require_temp=4.0)
        tid = Q.task_id_by_no(task_no)["id"]
        tp = TemperaturePage(admin_page).open()
        tp.add_record(tid, -22.0, 85.0, remark="PW低温越界", node_index=1)

        rec = Q.latest_temperature_bounds(task_no)
        assert rec and rec["s"] == 0, f"低温记录应判异常(0): {rec}"
        assert float(rec["mi"]) == 2.0 and float(rec["ma"]) == 6.0, \
            f"合格区间应取任务要求温度±2: {rec}"
        exc = Q.latest_exception_state(tid)
        assert exc and exc["t"] == "温度异常" and exc["hs"] == 0, \
            f"低温越界未生成温度异常单: {exc}"

        tp.expect_cell(task_no, -22.0, "cell-abnormal")
        tp.open_abnormal_analysis()
        assert tp.mini_stats() == (1, 0, 0), \
            f"低温应只计 1 条温度异常: {tp.mini_stats()}"
        tp.expect_remedy_category("温度偏低")
        tp.close_abnormal_analysis()

        tp.edit_detail_temp(task_no, -22.0, 4.0)
        row = Q.temperature_status_temp(rec['id'])
        assert row["s"] == 1 and float(row["t"]) == 4.0, \
            f"改温到合格区间后应重算为正常(1): {row}"
        tp.expect_cell(task_no, 4.0, "cell-normal")
        tp.expect_no_cell(task_no, -22.0, "cell-abnormal")

        tp.delete_record(task_no, 4.0)
        assert Q.count_temperature_by_task_id(task_no)["c"] == 0, "删除后温度记录仍存在"
        tp.filter_task(task_no)
        tp.expect_no_cell(task_no, 4.0, "cell-normal")
    finally:
        cleanup_task_cascade(remark)

def test_temperature_humidity_low_anomaly_remedy(admin_page):
    """F：湿度边界 —— 温度正常但湿度 50 低于牛奶标准 75~90：单元格仍正常，异常分析计湿度异常+补救「湿度过低」"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-HLOW-{suffix}"
    remark = f"PW-HLOW-{suffix}"
    try:
        insert_pw_task(task_no, cargo_type="牛奶", task_status=1,
                       remark=remark, require_temp=4.0)
        tid = Q.task_id_by_no(task_no)["id"]
        tp = TemperaturePage(admin_page).open()
        tp.add_record(tid, 4.0, 50.0, remark="PW湿度偏低", node_index=1)

        rec = Q.latest_temperature_status_humidity(task_no)
        assert rec and rec["s"] == 1 and float(rec["h"]) == 50.0, \
            f"温度正常、湿度 50 应落库且温度 status=1: {rec}"
        tp_excs = Q.exception_types_by_task(tid)
        types = [e["t"] for e in tp_excs]
        assert types == ["湿度异常"], f"应只生成 1 条湿度异常（不生成温度异常）: {tp_excs}"
        assert tp_excs[0]["hs"] == 0, f"湿度异常应为未处理: {tp_excs}"
        notice = Q.notice_id_by_task_id_latest(tid)
        assert notice, "湿度越界未生成告警通知"

        tp.expect_cell(task_no, 4.0, "cell-normal")
        tp.expect_no_cell(task_no, 4.0, "cell-abnormal")
        tp.open_abnormal_analysis()
        assert tp.mini_stats() == (0, 1, 0), \
            f"应只计 1 条湿度异常: {tp.mini_stats()}"
        tp.expect_remedy_category("湿度过低")
        tp.close_abnormal_analysis()
    finally:
        cleanup_task_cascade(remark)
