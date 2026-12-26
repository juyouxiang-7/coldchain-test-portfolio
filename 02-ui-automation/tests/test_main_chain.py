import pytest

from config import (DRIVER_PASSWORD, DRIVER_USERNAME, LOGIN_PASSWORD,
                    LOGIN_USERNAME, SUPPLIER_PASSWORD, SUPPLIER_USERNAME)
from pages.backend import PurchasePage
from pages.h5 import (H5CustomsPage, H5DriverPage, H5IndexPage, H5LoginPage,
                      H5OrderDetailPage, H5OrdersPage, H5SupplierPage)
from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_order_chain,
                        register_customer)
from utils import seed as S

GOODS_NAME = "越南黑虎虾"   # 归属 supplier1(id=1)，库存充足，标准温度 -1°C
QTY = 2


@pytest.mark.smoke
@pytest.mark.e2e
def test_order_to_signoff_main_chain(admin_page, h5_pages):
    """业务主链：C 端下单→支付 → B 端确认(自动派车+报关单) → 供应商接单 →
    H5 通关放行 → 司机出发/到达 → 客户确认收货(已签收)"""
    cust_page = h5_pages()
    sup_page = h5_pages()
    customs_page = h5_pages()
    driver_page = h5_pages()

    username, password = register_customer()
    order_no = None
    try:
        # 1. C 端注册客户：H5 下单
        H5LoginPage(cust_page).open().login_customer(username, password)
        H5IndexPage(cust_page).submit_order(GOODS_NAME, qty=QTY)
        order = Q.latest_customer_order_full(username)
        assert order, "C 端订单未落库"
        order_no, order_id = order["order_no"], order["id"]
        assert order["supplier_id"] == 1, f"测试商品应归属 supplier1: {order}"
        assert order["order_status"] == 0 and order["payment_status"] == 0, \
            f"新订单应为待确认未支付: {order}"

        # 2. C 端订单详情：模拟支付
        H5OrderDetailPage(cust_page).open(order_id).pay()
        assert Q.order_payment_status_by_id(order_id)["s"] == 1, "支付后 payment_status 应为 1"

        # 3. B 端采购页：确认订单 0→1（同事务自动生成运输任务 + 报关单）
        purchase = PurchasePage(admin_page).open()
        purchase.search(order_no)
        purchase.update_status(order_no, "已确认")
        assert Q.order_status_short_by_id(order_id)["s"] == 1, "确认后订单状态应为 1"
        task = Q.task_by_order_no(order_no)
        assert task, "确认订单未自动生成运输任务"
        decl = Q.declarations_by_order_no(order_no)
        assert decl and decl["customs_status"] == 0, f"未自动生成待报关单: {decl}"

        # 4. 供应商端：确认接单
        H5LoginPage(sup_page).open().login_staff(
            "供应商", SUPPLIER_USERNAME, SUPPLIER_PASSWORD, "supplier.html")
        sup = H5SupplierPage(sup_page).expect_loaded().switch_orders()
        sup.accept_order(order_no)
        assert Q.order_supplier_confirm_time_by_id(order_id)["t"] is not None, "接单确认时间未落库"

        # 5. H5 通关工作台：开始报关 → 放行（到达确认的前置门禁）
        H5LoginPage(customs_page).open().login_staff(
            "通关", LOGIN_USERNAME, LOGIN_PASSWORD, "customs.html")
        cus = H5CustomsPage(customs_page).expect_loaded()
        cus.advance(decl["declaration_no"], "开始报关")
        assert Q.declaration_customs_status_by_id(decl['id'])["s"] == 1
        cus.advance(decl["declaration_no"], "放行")
        assert Q.declaration_customs_status_by_id(decl['id'])["s"] == 2, "放行后报关单应为 2"

        # 6. 司机端：H5 只有 driver1 可登录；自动派车可能选中无 H5 账号的批测在岗司机，
        #    这里改派给 driver1 后再走司机端出发→到达（与 test_h5_driver 同一口径）
        driver_id = Q.driver_id_by_username(DRIVER_USERNAME)["id"]
        if task["driver_id"] != driver_id:
            S.update_task_driver_id(driver_id, task['id'])
        H5LoginPage(driver_page).open().login_staff(
            "司机", DRIVER_USERNAME, DRIVER_PASSWORD, "driver.html")
        drv = H5DriverPage(driver_page)
        drv.depart(task["task_no"])
        assert Q.task_status_by_id(task['id'])["s"] == 1, "出发后任务应为 1(运输中)"
        assert Q.order_status_short_by_id(order_id)["s"] == 2, "出发后订单应联动为 2(运输中)"

        drv.arrive(task["task_no"])
        assert Q.task_status_by_id(task['id'])["s"] == 2, "到达后任务应为 2(已完成)"
        assert Q.order_status_short_by_id(order_id)["s"] == 2, "任务完成不自动签收，订单应停在 2(运输中)"

        # 7. C 端订单列表：确认收货 → 已签收(3)
        orders_ui = H5OrdersPage(cust_page).open()
        orders_ui.receive(order_no)
        Q.wait_order_signed(order_id)
        # BUG-C-RECEIVE-UI：orders.html/order-detail.html 用 r.data.code 判成功（cApi 已拆包，应判 r.code），
        # 成功后前端仍弹「确认收货失败」且卡片停在运输中；后端已落库，重开列表断言持久化结果。
        # 该前端反馈缺陷由 test_h5_order.py::test_h5_confirm_receive_ui_feedback 单独跟踪。
        H5OrdersPage(cust_page).open().expect_status(order_no, "已签收")
    finally:
        cleanup_order_chain(order_no)
        cleanup_customer(username)
