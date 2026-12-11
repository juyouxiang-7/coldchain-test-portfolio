# -*- coding: utf-8 -*-
"""
采购订单管理页面 UI 自动化测试（pytest + PO + allure）

运行：在工程根目录（D:\\py_all_project\\coldchain）执行
    pytest script/test_03_purchase.py -v --alluredir report

依赖 fixture：conftest.py 的 get_driver（Chrome 实例，每个用例独立）
前置条件：冷鲜供应链应用已启动（http://localhost:8084），登录账号 admin/admin123
"""
import os
import time

import allure
import pymysql
import pytest

from page.backend_login_page import BackendLoginPage
from page.bk_purchase_page import BackendPurchase
from config import LOGIN_USERNAME, LOGIN_PASSWORD

# DB 探针：UI 断言之外对质落库值，专防「HTTP 200 假成功」（BUG-46 场景）
_DB = dict(host=os.getenv("DB_HOST", "localhost"),
           port=int(os.getenv("DB_PORT", "3306")),
           user=os.getenv("DB_USER", "root"),
           password=os.getenv("DB_PASSWORD", ""),
           database=os.getenv("DB_NAME", "transport_db"))


def db_order_status(order_no):
    with pymysql.connect(**_DB) as conn, conn.cursor() as cur:
        cur.execute("SELECT order_status FROM purchase_order WHERE order_no=%s", (order_no,))
        row = cur.fetchone()
        return row[0] if row else None


def db_remark(order_no):
    with pymysql.connect(**_DB) as conn, conn.cursor() as cur:
        cur.execute("SELECT remark FROM purchase_order WHERE order_no=%s", (order_no,))
        row = cur.fetchone()
        return row[0] if row else None


@pytest.fixture
def login(get_driver):
    """登录后台，返回登录页对象"""
    page = BackendLoginPage(get_driver)
    page.open_url()
    page.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return page


@pytest.fixture
def purchase_page(get_driver, login):
    """打开采购订单页面，返回页面对象"""
    page = BackendPurchase(get_driver)
    page.open_url()
    return page


@allure.feature("采购订单管理模块")
class TestBkPurchase:

    @allure.story("页面打开")
    @allure.title("采购订单页面能正常打开")
    def test_purchase_page_open(self, get_driver, login):
        """采购订单页面能正常打开（新建采购单按钮存在）"""
        page = BackendPurchase(get_driver)
        page.open_url()
        assert page.isElementExist(page.NEW_ORDER_BTN), "采购订单页未加载，新建采购单按钮不存在"

    @allure.story("新建采购单弹窗")
    @allure.title("点击新建采购单打开弹窗")
    def test_new_order_modal_open(self, purchase_page):
        """点击新建采购单，弹窗打开"""
        purchase_page.click_new_order()
        assert purchase_page.is_modal_open(), "新建采购单弹窗未打开"

    @allure.story("新建采购单弹窗")
    @allure.title("点击取消关闭弹窗")
    def test_cancel_closes_modal(self, purchase_page):
        """点击取消，弹窗关闭"""
        purchase_page.click_new_order()
        assert purchase_page.is_modal_open()
        purchase_page.click_cancel()
        time.sleep(0.5)
        assert not purchase_page.is_modal_open(), "点击取消后弹窗未关闭"

    @allure.story("新建采购单")
    @allure.title("完整新建采购单-搜索-删除闭环")
    def test_create_order_success_and_cleanup(self, purchase_page):
        """完整新建采购单 -> 搜索验证 -> 删除清理（数据自洽，不残留）"""
        purchase_page.click_new_order()
        order_no = purchase_page.create_order(remark="pytest链路测试订单")
        toast = purchase_page.get_toast()
        assert toast == "添加成功", f"新建采购单失败，提示: {toast}"

        # 列表刷新后取首行订单编号（RQ-04 B 起列表按 id desc 排序，最新在前）
        time.sleep(1)
        assert purchase_page.get_first_row_order_no() == order_no, "首行订单编号与新建不一致"

        # 按订单编号搜索，应精确命中 1 行（computed 实时过滤，无需点查询）
        purchase_page.search(order_no)
        time.sleep(1)
        assert purchase_page.get_order_row_count() == 1, \
            f"搜索 {order_no} 应返回 1 行，实际 {purchase_page.get_order_row_count()} 行"

        # 删除该订单并验证
        purchase_page.delete_order_by_no(order_no)
        toast = purchase_page.get_toast()
        assert "删除成功" in toast, f"删除采购单失败，提示: {toast}"

    @allure.story("新建采购单")
    @allure.title("缺必填字段保存被拦截")
    def test_create_order_missing_required(self, purchase_page):
        """缺必填字段（只填订单编号）保存，前端应拦截并提示"""
        purchase_page.click_new_order()
        purchase_page.input_order_no("PO-缺字段测试")
        purchase_page.click_save()
        toast = purchase_page.get_toast()
        assert "必填" in toast, f"缺少必填字段应提示必填，实际提示: {toast}"
        purchase_page.click_cancel()

    @allure.story("列表查询")
    @allure.title("搜索不存在的关键字返回 0 行")
    def test_search_no_result(self, purchase_page):
        """搜索不存在的关键字，列表应为 0 行"""
        purchase_page.search("ZZZ-不存在的采购单")
        time.sleep(1)
        assert purchase_page.get_order_row_count() == 0, "搜索不存在的关键字应返回 0 行"

    @allure.story("列表查询")
    @allure.title("按状态筛选待确认，所有行状态一致")
    def test_filter_status_pending(self, purchase_page):
        """新建待确认订单后按状态筛选'待确认'，所有行状态一致并清理"""
        purchase_page.click_new_order()
        purchase_page.create_order(order_status="待确认", remark="筛选测试订单")
        assert purchase_page.get_toast() == "添加成功"
        time.sleep(1)
        order_no = purchase_page.get_first_row_order_no()

        purchase_page.filter_status("待确认")
        time.sleep(1)
        statuses = purchase_page.get_row_status_texts()
        assert statuses, "筛选'待确认'后列表为空"
        assert all(s == "待确认" for s in statuses), f"存在非'待确认'状态行: {statuses}"

        purchase_page.waitForElementInvisible(purchase_page.TOAST_MSG)
        # 清理测试数据
        purchase_page.delete_order_by_no(order_no)
        toast = purchase_page.get_toast()
        assert "删除成功" in toast, f"清理失败，提示: {toast}"

    @allure.story("状态流转")
    @allure.title("未支付订单确认被拒：提示原因且状态不变（含落库对质）")
    def test_confirm_unpaid_rejected(self, purchase_page):
        """先款后货业务规则：未支付订单(orderStatus=0→1)走自动排任务路径，
        后端因 payment_status=0 拒绝。BUG-47 修复后前端能正确展示拒绝原因，
        状态保持待确认，并用 DB 探针对质落库（防 HTTP 200 假成功，BUG-46）。
        正向确认链路（已支付+商品明细+路线车辆司机齐备）数据前置重，归接口层覆盖。"""
        purchase_page.click_new_order()
        order_no = purchase_page.create_order(remark="未支付确认拒绝测试")
        assert purchase_page.get_toast() == "添加成功"
        time.sleep(1)

        purchase_page.update_status_by_no(order_no, "已确认")
        toast = purchase_page.get_toast()
        assert "尚未支付" in toast, f"未支付订单确认应被拒绝并提示原因，实际提示: {toast}"
        time.sleep(1)
        assert purchase_page.get_status_by_no(order_no) == "待确认", \
            f"被拒绝后状态应仍为待确认，实际: {purchase_page.get_status_by_no(order_no)}"
        assert db_order_status(order_no) == 0, "被拒绝后落库状态必须仍为 0（待确认）"

        # 失败分支前端不关弹窗，先取消再清理
        purchase_page.click_cancel()
        purchase_page.delete_order_by_no(order_no)
        assert "删除成功" in purchase_page.get_toast(), "清理失败"

    @allure.story("状态流转")
    @allure.title("编辑采购单修改备注：保存成功且状态不变")
    def test_update_remark_success(self, purchase_page):
        """编辑弹窗正向路径：改备注保存 -> toast 修改成功 -> 状态不变 -> 落库备注更新 -> 清理"""
        purchase_page.click_new_order()
        order_no = purchase_page.create_order(remark="编辑备注前")
        assert purchase_page.get_toast() == "添加成功"
        time.sleep(1)

        purchase_page.update_remark_by_no(order_no, "备注已被pytest修改")
        toast = purchase_page.get_toast()
        assert toast == "修改成功", f"修改备注失败，提示: {toast}"
        time.sleep(1)
        assert purchase_page.get_status_by_no(order_no) == "待确认", "仅改备注不应影响订单状态"
        assert db_remark(order_no) == "备注已被pytest修改", "落库备注未更新（假成功嫌疑）"

        purchase_page.delete_order_by_no(order_no)
        assert "删除成功" in purchase_page.get_toast(), "清理失败"
