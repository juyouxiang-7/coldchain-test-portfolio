"""幂等与重复操作：重复支付/取消/收货/出发/到达/接单/报关推进/温控补录，前端双击防重。"""
import uuid
from datetime import datetime, timedelta

from config import (DRIVER_PASSWORD, DRIVER_USERNAME, LOGIN_PASSWORD,
                    LOGIN_USERNAME, SUPPLIER_PASSWORD, SUPPLIER_USERNAME)
from pages.api import ApiSession
from pages.h5 import H5IndexPage, H5LoginPage
"""幂等与重复操作：重复支付/取消/收货/出发/到达/接单/报关推进/温控补录，前端双击防重。"""

from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_declaration_by_no,
                        cleanup_order, cleanup_order_chain, cleanup_task_cascade,
                        insert_pw_declaration, insert_pw_order, insert_pw_task,
                        register_customer, restore_goods_stock)
from utils import seed as S

def _driver_id():
    return Q.driver_id_by_username(DRIVER_USERNAME)["id"]

def _customer_with_order(qty=1):
    goods = Q.sale_goods_brief()
    assert goods, "缺少有库存的在售商品"
    username, password = register_customer()
    api = ApiSession().login_h5("customer", username, password)
    r = api.create_order(goods["id"], 1, qty)
    assert r.code == 200, f"下单失败: {r}"
    return goods, username, api, r.data["id"]

def _restore(goods):
    cur = Q.goods_stock_by_id(goods['id'])["stock"]
    if cur < goods["stock"]:
        restore_goods_stock(goods["id"], goods["stock"] - cur)

def test_pay_twice_second_rejected_and_state_unchanged():
    goods, username, api, order_id = _customer_with_order(1)
    try:
        assert api.pay_order(order_id).code == 200, "首次支付应成功"
        pay_time = Q.order_pay_time_by_id(order_id)["pay_time"]
        assert pay_time is not None, "支付时间未落库"

        second = api.pay_order(order_id)
        assert second.code == 400 and "请勿重复支付" in second.msg, \
            f"重复支付应被业务拒绝: {second}"
        row = Q.order_payment_status_pay_time_by_id(order_id)
        assert row["payment_status"] == 1 and row["pay_time"] == pay_time, \
            f"重复支付改动了订单: {row}"
    finally:
        _restore(goods)
        cleanup_customer(username)

def test_cancel_twice_second_rejected_and_state_unchanged():
    goods, username, api, order_id = _customer_with_order(2)
    try:
        assert api.cancel_order(order_id).code == 200, "首次取消应成功"
        assert Q.order_status_short_by_id(order_id)["s"] == 4

        second = api.cancel_order(order_id)
        assert second.code == 400 and "不可取消" in second.msg, \
            f"重复取消应被业务拒绝: {second}"
        assert Q.order_status_short_by_id(order_id)["s"] == 4, "重复取消改动了订单状态"
    finally:
        _restore(goods)
        cleanup_customer(username)

def test_receive_twice_second_rejected():
    username, password = register_customer()
    suffix = uuid.uuid4().hex[:8].upper()
    order_no = f"PWI-{suffix}"
    task_no = f"PWT-{suffix}"
    try:
        cust = Q.customer_id_by_username(username)
        insert_pw_order(order_no, supplier_id=1, order_status=2, payment_status=1,
                        total_amount=10, remark="PW幂等-收货", customer_id=cust["id"])
        S.insert_probe_task_idempotent(task_no, order_no)
        order_id = Q.order_id_by_no(order_no)["id"]
        api = ApiSession().login_h5("customer", username, password)

        first = api.receive_order(order_id)
        assert first.code == 200, f"首次确认收货应成功: {first}"
        assert Q.order_status_short_by_id(order_id)["s"] == 3

        second = api.receive_order(order_id)
        assert second.code == 400 and "不可确认收货" in second.msg, \
            f"重复收货应被业务拒绝: {second}"
        assert Q.order_status_short_by_id(order_id)["s"] == 3, "重复收货改动了订单状态"
    finally:
        cleanup_order_chain(order_no, restore_stock=False)
        cleanup_customer(username)

def test_driver_depart_and_arrive_twice_rejected():
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-{suffix}"
    remark = f"PW幂等-司机-{suffix}"
    try:
        insert_pw_task(task_no, task_status=0, remark=remark, driver_id=_driver_id())
        tid = Q.task_id_by_no(task_no)["id"]
        api = ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)

        assert api.driver_depart(tid).code == 200, "首次出发应成功"
        again = api.driver_depart(tid)
        assert again.code == 400 and "仅待出发" in again.msg, f"重复出发应被拒绝: {again}"
        assert Q.task_status_by_id(tid)["s"] == 1

        assert api.driver_arrive(tid).code == 200, "首次到达应成功"
        again = api.driver_arrive(tid)
        assert again.code == 400 and "仅运输中" in again.msg, f"重复到达应被拒绝: {again}"
        assert Q.task_status_by_id(tid)["s"] == 2
    finally:
        cleanup_task_cascade(remark)

def test_duplicate_temperature_report_at_same_time_rejected():
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-{suffix}"
    remark = f"PW幂等-温控-{suffix}"
    try:
        insert_pw_task(task_no, task_status=1, remark=remark, driver_id=_driver_id())
        tid = Q.task_id_by_no(task_no)["id"]
        api = ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)
        record_time = (datetime.now() - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M")

        first = api.report_temperature(tid, 4.0, record_time=record_time, remark="PW幂等-温控")
        assert first.code == 200, f"首次温控上报应成功: {first}"
        second = api.report_temperature(tid, 4.0, record_time=record_time, remark="PW幂等-温控")
        assert second.code == 400 and ("重复" in second.msg or "已存在" in second.msg), \
            f"同任务同车同刻重复上报应被业务拒绝: {second}"
        cnt = Q.count_temperature_by_task_id(task_no)["c"]
        assert cnt == 1, f"重复上报产生了 {cnt} 条温控记录"
    finally:
        cleanup_task_cascade(remark)

def test_supplier_accept_twice_second_rejected():
    suffix = uuid.uuid4().hex[:8].upper()
    order_no = f"PWP-{suffix}"
    try:
        insert_pw_order(order_no, order_status=1, payment_status=0, remark="PW幂等-接单")
        order_id = Q.order_id_by_no(order_no)["id"]
        api = ApiSession().login_h5("supplier", SUPPLIER_USERNAME, SUPPLIER_PASSWORD)

        assert api.supplier_accept(order_id).code == 200, "首次接单确认应成功"
        confirm = Q.order_supplier_confirm(order_id)
        assert confirm["t"] is not None and confirm["b"] == "supplier#1", \
            f"接单确认信息未落库: {confirm}"

        second = api.supplier_accept(order_id)
        assert second.code == 400 and "重复" in second.msg, f"重复接单确认应被拒绝: {second}"
        after = Q.order_supplier_confirm(order_id)
        assert after == confirm, f"重复接单改动了确认信息: {confirm} -> {after}"
    finally:
        cleanup_order(order_no)

def test_customs_illegal_transition_rejected():
    suffix = uuid.uuid4().hex[:8].upper()
    order_no = f"PWD-{suffix}"
    decl_no = f"CNPW{suffix}"
    try:
        insert_pw_order(order_no, order_status=0, payment_status=0, remark="PW幂等-通关")
        insert_pw_declaration(order_no, decl_no, customs_status=0)
        decl_id = Q.declaration_id_by_no(decl_no)["id"]
        api = ApiSession().login_h5("customs", LOGIN_USERNAME, LOGIN_PASSWORD)

        # 0(待报关) 不能直接跳 2(放行)
        skip = api.customs_advance(decl_id, 2)
        assert skip.code == 400 and "非法状态流转" in skip.msg, \
            f"跨状态推进应被拒绝: {skip}"
        assert Q.declaration_customs_status_by_id(decl_id)["s"] == 0

        assert api.customs_advance(decl_id, 1).code == 200, "推进 0→1 应成功"
        repeat = api.customs_advance(decl_id, 1)
        assert repeat.code == 400 and "非法状态流转" in repeat.msg, \
            f"重复推进到同一状态应被拒绝: {repeat}"
        assert Q.declaration_customs_status_by_id(decl_id)["s"] == 1
    finally:
        cleanup_declaration_by_no(decl_no)
        cleanup_order(order_no)

def test_h5_order_double_click_submits_once(h5_page):
    goods = Q.sale_goods_brief()
    assert goods, "缺少有库存的在售商品"
    username, password = register_customer()
    try:
        H5LoginPage(h5_page).open().login_customer(username, password)
        H5IndexPage(h5_page).submit_order_double_click(goods["goods_name"], qty=2)
        cnt = Q.count_orders_by_customer_username(username)["c"]
        assert cnt == 1, f"双击确认下单生成了 {cnt} 条订单"
        cur = Q.goods_stock_by_id(goods['id'])["stock"]
        assert cur == goods["stock"] - 2, \
            f"双击下单库存应只扣一次: {goods['stock']} -> {cur}"
    finally:
        _restore(goods)
        cleanup_customer(username)
