import uuid

from pages.h5 import H5LoginPage, H5TracePage

from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_order_chain, insert_pw_order,
                        insert_pw_task, insert_pw_temperature, register_customer)

def _seed_task_for(username, order_no, task_no, cargo_type, task_status=1):
    cust = Q.customer_id_by_username(username)
    insert_pw_order(order_no, order_status=1, customer_id=cust["id"], remark="PW冒烟-溯源")
    insert_pw_task(task_no, cargo_type=cargo_type, task_status=task_status,
                   remark="PW冒烟-溯源", order_no=order_no)

def test_h5_trace_timeline_for_own_task(h5_page):
    username, password = register_customer()
    suffix = uuid.uuid4().hex[:8].upper()
    order_no, task_no = f"PWC-TR-{suffix}", f"PWT-TR-{suffix}"
    try:
        _seed_task_for(username, order_no, task_no, "PW溯源榴莲")
        insert_pw_temperature(task_no, "曼谷冷链中心", 3.5, status=1, minutes_ago=180)
        insert_pw_temperature(task_no, "磨憨口岸", 9.8, status=0, minutes_ago=60)

        H5LoginPage(h5_page).open().login_customer(username, password)
        tp = H5TracePage(h5_page).open(task_no)
        tp.expect_task("PW溯源榴莲", task_no)
        tp.expect_nodes(2)
        titles = tp.titles()
        assert "曼谷冷链中心" in titles[0] and "磨憨口岸" in titles[1], \
            f"溯源节点顺序不符: {titles}"
        tp.expect_bad_nodes(1)
    finally:
        cleanup_order_chain(order_no, restore_stock=False)
        cleanup_customer(username)

def test_h5_trace_empty_not_found_and_input_guard(h5_page):
    username, password = register_customer()
    other, other_pwd = register_customer()
    suffix = uuid.uuid4().hex[:8].upper()
    order_no, task_no = f"PWC-TE-{suffix}", f"PWT-TE-{suffix}"
    try:
        _seed_task_for(username, order_no, task_no, "PW无记录货", task_status=0)
        H5LoginPage(h5_page).open().login_customer(username, password)

        tp = H5TracePage(h5_page).open(task_no)
        tp.expect_empty_traces()

        tp.open()
        tp.search_empty()
        tp.expect_toast("请输入任务编号")

        # 他人账号查同一任务：无权查看，统一提示未找到或无权查看
        H5LoginPage(h5_page).open().login_customer(other, other_pwd)
        tp2 = H5TracePage(h5_page).open(task_no)
        tp2.expect_not_found()
    finally:
        cleanup_order_chain(order_no, restore_stock=False)
        cleanup_customer(username)
        cleanup_customer(other)
