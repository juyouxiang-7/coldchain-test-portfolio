"""首页看板与溯源导出：看板卡片/订单趋势与 DB 对账、溯源导出 JSON 与查询一致。"""
import datetime
import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
from pages.backend import IndexPage, TracePage
"""首页看板与溯源导出：看板卡片/订单趋势与 DB 对账、溯源导出 JSON 与查询一致。"""

from utils import queries as Q
from utils.seed import (cleanup_task_cascade, insert_pw_task,
                        insert_pw_temperature)

def _admin():
    return ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)

def test_dashboard_cards_and_order_trend_match_db(admin_page):
    """首页看板：活跃任务/运输中/任务总数与 DB 一致；订单趋势连续且逐日计数与 DB 一致，图表 canvas 已渲染"""
    a = _admin()
    total_tasks = Q.count_tasks_not_deleted()["c"]
    active = Q.count_active_tasks()["c"]
    transporting = Q.count_transporting_tasks()["c"]

    # 订单趋势接口：日期连续、末日=今日、逐日计数与 purchase_order.order_time 聚合一致
    r = a.get("/stat/orderTrend")
    assert r.code == 200, f"订单趋势接口失败: {r}"
    dates = r.data["dates"]
    counts = r.data["counts"]
    assert len(dates) == len(counts) and len(dates) >= 30, f"趋势长度异常: {len(dates)}/{len(counts)}"
    assert dates[-1] == datetime.date.today().isoformat(), f"趋势末日应为今日: {dates[-1]}"
    for i in range(len(dates) - 1):
        d0 = datetime.date.fromisoformat(dates[i])
        d1 = datetime.date.fromisoformat(dates[i + 1])
        assert (d1 - d0).days == 1, f"趋势日期不连续: {dates[i]} → {dates[i+1]}"
    for day, cnt in list(zip(dates, counts))[-5:]:
        exp = Q.count_orders_on_day(day)["c"]
        assert cnt == exp, f"订单趋势 {day} 与 DB 不符: {cnt} vs {exp}"

    # 首页卡片数字与 DB 一致
    ip = IndexPage(admin_page).open().wait_dashboard()
    assert ip.stat_card_value("活跃任务") == str(active), \
        f"活跃任务卡片不符: {ip.stat_card_text('活跃任务')} vs {active}"
    assert str(total_tasks) in ip.stat_card_text("活跃任务"), \
        f"任务总数卡片不符: {ip.stat_card_text('活跃任务')} vs {total_tasks}"
    trans_val = ip.stat_card_value("运输中")
    assert trans_val.replace("个", "").strip() == str(transporting), \
        f"运输中卡片不符: {trans_val} vs {transporting}"

    # 订单趋势图 / 异常分布图 canvas 已真实渲染
    ip.expect_charts_rendered()

def test_trace_export_report_json_matches_query(admin_page):
    """溯源导出：下载 JSON，traceCount/traces 与查询一致，字段同构，文件名含任务号"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWEXP-{suffix}"
    remark = f"PW导出-{suffix}"
    try:
        insert_pw_task(task_no, task_status=1, remark=remark)
        plate = "PW-EXP-01"
        insert_pw_temperature(task_no, "凭祥冷链中心", 4.0, status=1, remark="PW导出-站点1",
                              minutes_ago=30, plate=plate)
        insert_pw_temperature(task_no, "友谊关口岸", 5.2, status=1, remark="PW导出-站点2",
                              minutes_ago=20, plate=plate)
        insert_pw_temperature(task_no, "广州销地仓", 3.6, status=1, remark="PW导出-站点3",
                              minutes_ago=10, plate=plate)
        tp = TracePage(admin_page).open()
        qdata = tp.select_task(task_no)
        qt = qdata.get("traces") or []
        assert len(qt) >= 3, f"溯源查询应包含 3 条温控轨迹: {len(qt)}"

        fname, body = tp.export_report()
        assert fname.startswith(f"溯源报告_{task_no}") and fname.endswith(".json"), \
            f"导出文件名不符: {fname}"
        assert body.get("code") == 200, f"导出返回异常: {body}"
        data = body.get("data") or {}
        traces = data.get("traces") or []
        assert data.get("traceCount") == len(traces) == len(qt), \
            f"导出条数不符: traceCount={data.get('traceCount')} traces={len(traces)} query={len(qt)}"
        keys = ("title", "time", "desc", "location", "vehicleNo", "temperature", "status", "type")
        for i, (x, y) in enumerate(zip(qt, traces)):
            for k in keys:
                assert x.get(k) == y.get(k), f"导出第 {i} 条字段 {k} 与查询不一致: {x.get(k)} vs {y.get(k)}"
    finally:
        cleanup_task_cascade(remark)
