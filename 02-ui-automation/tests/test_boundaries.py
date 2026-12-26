"""边界值：温度合格区间闭区间端点、下单数量边界、湿度 0~100 端点。"""
import uuid
from datetime import datetime, timedelta

from config import DRIVER_PASSWORD, DRIVER_USERNAME
from pages.api import ApiSession
"""边界值：温度合格区间闭区间端点、下单数量边界、湿度 0~100 端点。"""

from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_goods_by_no,
                        cleanup_task_cascade, insert_pw_task, register_customer)
from utils import seed as S

def _driver_api():
    return ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)

def _driver_id():
    return Q.driver_id_by_username(DRIVER_USERNAME)["id"]

def _record_time(minutes_ago):
    return (datetime.now() - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%d %H:%M")

def test_temperature_boundary_endpoints_inclusive():
    """任务要求 4.0℃ → 合格闭区间 [2.0, 6.0]：端点正常，越端点 0.01 判异常"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWB-{suffix}"
    remark = f"PW边界-温度-{suffix}"
    try:
        insert_pw_task(task_no, task_status=1, remark=remark,
                       driver_id=_driver_id(), require_temp=4.0)
        tid = Q.task_id_by_no(task_no)["id"]
        api = _driver_api()

        cases = [
            (2.0, False, "下端点 2.0 应判正常"),
            (6.0, False, "上端点 6.0 应判正常"),
            (1.99, True, "低于下端点 0.01 应判异常"),
            (6.01, True, "高于上端点 0.01 应判异常"),
        ]
        for i, (temp, expect_abnormal, label) in enumerate(cases):
            r = api.report_temperature(tid, temp, record_time=_record_time(60 - i * 10),
                                       remark=f"PW边界-{i}")
            assert r.code == 200, f"温控上报失败({temp}): {r}"
            assert r.data.get("abnormal") is expect_abnormal, f"{label}: {r}"

        rows = {float(row["current_temp"]): row for row in
                Q.temperature_records_basic(task_no)}
        assert len(rows) == 4, f"温控记录数不符: {rows}"
        for temp, expect_abnormal, label in cases:
            row = rows.get(temp)
            assert row is not None, f"缺少 {temp} 的温度记录"
            assert (row["status"] == 0) is expect_abnormal, f"{label}: {row}"
            assert float(row["min_temp"]) == 2.0 and float(row["max_temp"]) == 6.0, \
                f"合格区间应为任务要求温度 ±2（[2.0, 6.0]）: {row}"

        # 两条越界同任务只生成一条未处理异常（告警去重），并带一条通知
        exc_cnt = Q.count_exception_by_task_id(tid)["c"]
        assert exc_cnt == 1, f"同任务未处理温度异常应去重为 1 条: {exc_cnt}"
    finally:
        cleanup_task_cascade(remark)

def test_humidity_boundary_endpoints():
    """湿度合法值域 [0, 100] 闭区间：0 与 100 接受，-1 与 101 拒绝"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWB-{suffix}"
    remark = f"PW边界-湿度-{suffix}"
    try:
        insert_pw_task(task_no, task_status=1, remark=remark,
                       driver_id=_driver_id(), require_temp=4.0)
        tid = Q.task_id_by_no(task_no)["id"]
        api = _driver_api()

        ok_0 = api.report_temperature(tid, 4.0, humidity=0,
                                      record_time=_record_time(50), remark="PW边界-湿0")
        assert ok_0.code == 200, f"湿度 0 应允许: {ok_0}"
        ok_100 = api.report_temperature(tid, 4.0, humidity=100,
                                        record_time=_record_time(40), remark="PW边界-湿100")
        assert ok_100.code == 200, f"湿度 100 应允许: {ok_100}"

        low = api.report_temperature(tid, 4.0, humidity=-1,
                                     record_time=_record_time(30), remark="PW边界-湿-1")
        assert low.code == 400 and "湿度" in low.msg, f"湿度 -1 应被拒绝: {low}"
        high = api.report_temperature(tid, 4.0, humidity=101,
                                      record_time=_record_time(20), remark="PW边界-湿101")
        assert high.code == 400 and "湿度" in high.msg, f"湿度 101 应被拒绝: {high}"

        rows = Q.temperature_humidities(task_no)
        vals = sorted(row["current_humidity"] for row in rows)
        assert vals == [0, 100], f"越界湿度不应入库: {vals}"
    finally:
        cleanup_task_cascade(remark)

def test_order_quantity_boundaries():
    """下单数量：0/负数拒、小数拒、超库存拒且不扣库存、正好等于库存成功并自动下架"""
    suffix = uuid.uuid4().hex[:6].upper()
    goods_no = f"PWBND-{suffix}"
    username, password = register_customer()
    try:
        S.insert_probe_goods_stock3(goods_no, f'PW边界商品-{suffix}')
        goods_id = Q.goods_id_by_no(goods_no)["id"]
        api = ApiSession().login_h5("customer", username, password)

        for qty, frag in ((0, "购买数量必须大于0"), (-1, "购买数量必须大于0"),
                          (1.5, "购买数量必须为整数件数")):
            r = api.create_order(goods_id, 1, qty)
            assert r.code == 400 and frag in r.msg, f"数量 {qty} 应被拒绝: {r}"

        over = api.create_order(goods_id, 1, 4)
        assert over.code == 400 and "库存不足" in over.msg and "3" in over.msg, \
            f"超库存下单应被拒绝并提示余量: {over}"

        # 以上非法请求都不能扣库存、不能落订单
        stock = Q.goods_stock_by_id(goods_id)["stock"]
        assert stock == 3, f"非法下单改动了库存: {stock}"
        order_cnt = Q.count_orders_by_customer_username(username)["c"]
        assert order_cnt == 0, f"非法下单落了 {order_cnt} 条订单"

        # 正好等于库存：成功、库存归零并自动下架
        ok = api.create_order(goods_id, 1, 3)
        assert ok.code == 200, f"数量等于库存应成功: {ok}"
        after = Q.goods_stock_status_by_id(goods_id)
        assert after["stock"] == 0, f"下单后库存应归零: {after}"
        assert after["status"] == 0, f"售罄后商品应自动下架: {after}"
        order_id = ok.data["id"]
        row = Q.order_total_amount_status_by_id(order_id)
        assert float(row["total_amount"]) == 30.0 and row["order_status"] == 0, \
            f"订单金额/状态不符: {row}"
        item = Q.order_item_goods_num_by_order_no(ok.data['orderNo'])
        assert float(item["goods_num"]) == 3.0, f"订单明细数量不符: {item}"
    finally:
        cleanup_customer(username)
        cleanup_goods_by_no(goods_no)
