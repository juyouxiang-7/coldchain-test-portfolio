import uuid
from datetime import datetime, timedelta

from config import DRIVER_PASSWORD, DRIVER_USERNAME
from pages.api import ApiSession

from utils import queries as Q
from utils.seed import cleanup_task_cascade, insert_pw_task

def _ago(minutes):
    return (datetime.now() - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")

def _latest_temp(task_no):
    return Q.latest_temperature_humidity(task_no)

def _task_exceptions(task_id):
    return list(Q.exception_states_by_task(task_id))

def test_h5_humidity_report_chain_and_thresholds():
    """H：H5 湿度上报全链 —— 可选缺省落 NULL；合法落库；101/非法格式 400；低于货物标准生成湿度异常且不改温度 status；未处置去重"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-HUM-{suffix}"
    remark = f"PW-HUM-{suffix}"
    try:
        # 牛奶：湿度标准 75~90，温度要求 4℃（合格区间 2~6℃）
        insert_pw_task(task_no, cargo_type="牛奶", task_status=1,
                       remark=remark, require_temp=4.0)
        tid = Q.task_id_by_no(task_no)["id"]
        api = ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)

        # 1) 不带湿度：湿度落库 NULL，温度正常且无异常单
        r = api.report_temperature(tid, 4.0, record_time=_ago(5),
                                   remark=remark + "-无湿度")
        assert r.code == 200, f"无湿度上报应成功: {r}"
        row = _latest_temp(task_no)
        assert row and row["h"] is None and row["s"] == 1, \
            f"未传湿度应落 NULL 且温度正常: {row}"
        assert _task_exceptions(tid) == [], "无湿度正常上报不应生成异常"

        # 2) 合法湿度 80（牛奶标准 75~90 内）→ 落库且不告警
        r = api.report_temperature(tid, 4.0, humidity=80, record_time=_ago(4),
                                   remark=remark + "-湿度80")
        assert r.code == 200 and "温控上报成功" in r.msg, f"合法湿度上报应成功: {r}"
        row = _latest_temp(task_no)
        assert float(row["h"]) == 80.0 and row["s"] == 1, f"湿度 80 落库不符: {row}"
        assert _task_exceptions(tid) == [], "湿度在标准内不应生成异常"
        before = Q.count_temperature_by_task_id(task_no)["c"]

        # 3) 非法湿度：101 越界 / 非数值 → 400 且不落库
        r = api.report_temperature(tid, 4.0, humidity=101, record_time=_ago(3))
        assert r.code == 400 and "湿度" in r.msg, f"湿度 101 应 400: {r}"
        r = api.report_temperature(tid, 4.0, humidity="abc", record_time=_ago(3))
        assert r.code == 400 and "湿度" in r.msg, f"非数值湿度应 400: {r}"
        after_bad = Q.count_temperature_by_task_id(task_no)["c"]
        assert after_bad == before, f"非法湿度不应落库: {before} -> {after_bad}"

        # 4) 湿度 50 低于牛奶标准 75 → 生成未处理「湿度异常」+ 告警通知，但不篡改温度 status
        r = api.report_temperature(tid, 4.0, humidity=50, record_time=_ago(2),
                                   location="曼谷冷链中心", remark=remark + "-湿度50")
        assert r.code == 200, f"低湿度上报应成功: {r}"
        row = _latest_temp(task_no)
        assert float(row["h"]) == 50.0 and row["s"] == 1, \
            f"湿度异常不应篡改温度 status: {row}"
        excs = _task_exceptions(tid)
        assert len(excs) == 1 and excs[0]["t"] == "湿度异常" and excs[0]["hs"] == 0, \
            f"低湿度异常单不符: {excs}"
        notice = Q.notice_id_by_task_id_latest(tid)
        assert notice, "湿度越界未生成告警通知"

        # 5) 未处置前再次低湿度：同任务同类型未处理去重，不新增异常单
        r = api.report_temperature(tid, 4.0, humidity=45, record_time=_ago(1),
                                   location="曼谷冷链中心", remark=remark + "-湿度45")
        assert r.code == 200, f"再次低湿度上报应成功: {r}"
        again = _task_exceptions(tid)
        assert [e["id"] for e in again] == [excs[0]["id"]], \
            f"未处置重复低湿度不应新增异常单: {again}"
    finally:
        cleanup_task_cascade(remark)
