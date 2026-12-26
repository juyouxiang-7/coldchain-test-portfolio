import uuid

from pages.api import ApiSession
from pages.h5 import H5LoginPage, H5OrderDetailPage

from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_order_chain, insert_pw_order,
                        insert_pw_task, insert_pw_temperature, register_customer)

def _seed_order(username, order_no, task_no, remark, cargo="PW跟踪货",
                task_status=1):
    cust = Q.customer_id_by_username(username)
    assert cust, f"客户不存在: {username}"
    insert_pw_order(order_no, supplier_id=1, warehouse_id=1, order_status=1,
                    payment_status=1, total_amount=18.0, remark=remark,
                    customer_id=cust["id"])
    insert_pw_task(task_no, cargo_type=cargo, task_status=task_status,
                   remark=remark, order_no=order_no)
    return Q.order_id_by_no(order_no)["id"]

def test_h5_order_detail_tracking_and_temp_chart(h5_page):
    """C：C 端订单详情 —— 运输跟踪任务号/状态 + 温度轨迹时间线 + 折线图渲染"""
    username, password = register_customer()
    suffix = uuid.uuid4().hex[:8].upper()
    order_no, task_no = f"PWC-TRK-{suffix}", f"PWT-TRK-{suffix}"
    remark = f"PW-TRK-{suffix}"
    try:
        oid = _seed_order(username, order_no, task_no, remark)
        insert_pw_temperature(task_no, "曼谷冷链中心", 3.5, status=1,
                              plate="PW-TRK-01", minutes_ago=30)
        insert_pw_temperature(task_no, "磨憨口岸", 8.0, status=0,
                              plate="PW-TRK-01", minutes_ago=10)

        H5LoginPage(h5_page).open().login_customer(username, password)
        od = H5OrderDetailPage(h5_page).open(oid)
        od.expect_tracking(task_no)
        od.expect_temp_nodes(2)
        texts = od.temp_nodes().all_inner_texts()
        assert "曼谷冷链中心" in texts[0] and "3.5" in texts[0], f"首节点不符: {texts}"
        # 模板直接输出 currentTemp 原始值：8.0 在页面显示为 8°C
        assert "磨憨口岸" in texts[1] and "8°C" in texts[1], f"次节点不符: {texts}"
        od.expect_temp_chart_visible()
    finally:
        cleanup_order_chain(order_no, restore_stock=False)
        cleanup_customer(username)

def test_h5_order_track_dedup_same_location_within_120s(h5_page):
    """C：温度轨迹去重 —— 同地点 ≤120s 相邻记录合并展示，底层接口仍返回全量"""
    username, password = register_customer()
    suffix = uuid.uuid4().hex[:8].upper()
    order_no, task_no = f"PWC-DD-{suffix}", f"PWT-DD-{suffix}"
    remark = f"PW-DD-{suffix}"
    try:
        oid = _seed_order(username, order_no, task_no, remark)
        # 首条：系统出发自动登记（快照）
        insert_pw_temperature(task_no, "曼谷冷链中心", 3.0, status=1,
                              plate="PW-DD-01", minutes_ago=30, remark="出发自动登记")
        # 次条：司机 1 分钟后同地点（带括号后缀，基名一致）→ 合并为一条，优先司机采集
        insert_pw_temperature(task_no, "曼谷冷链中心（装货区）", 4.5, status=1,
                              plate="PW-DD-01", minutes_ago=29, remark="司机首报")
        # 第三条：不同地点 → 保留
        insert_pw_temperature(task_no, "磨憨口岸", 7.0, status=1,
                              plate="PW-DD-01", minutes_ago=10, remark="口岸复测")

        api = ApiSession().login_customer(username, password)
        track = api.get(f"/c/order/track/{order_no}")
        assert track.code == 200, f"运输跟踪接口失败: {track}"
        assert len(track.data["temperatures"]) == 3, \
            f"接口应返回全量 3 条原始记录: {len(track.data['temperatures'])}"

        H5LoginPage(h5_page).open().login_customer(username, password)
        od = H5OrderDetailPage(h5_page).open(oid)
        od.expect_tracking(task_no)
        od.expect_temp_nodes(2)
        texts = od.temp_nodes().all_inner_texts()
        assert "4.5" in texts[0] and "含出发自动登记" in texts[0], \
            f"同地点 ≤120s 应由司机采集覆盖并并入快照说明: {texts}"
        assert "7°C" in texts[1] and "磨憨口岸" in texts[1], f"第三条应保留: {texts}"
        od.expect_temp_chart_visible()
    finally:
        cleanup_order_chain(order_no, restore_stock=False)
        cleanup_customer(username)
