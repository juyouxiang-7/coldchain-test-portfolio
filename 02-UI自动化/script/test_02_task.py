# -*- coding: utf-8 -*-
"""
运输任务管理页面 UI 自动化测试（pytest + PO + allure）

运行：在工程根目录（D:\\py_all_project\\coldchain）执行
    pytest script/test_02_task.py -v --alluredir report

依赖 fixture：conftest.py 的 get_driver（Chrome 实例，每个用例独立）
前置条件：冷鲜供应链应用已启动（http://localhost:8084），登录账号 admin/admin123
"""
import time

import allure
import pytest

from page.backend_login_page import BackendLoginPage
from page.bk_task_page import BackendTask
from config import LOGIN_USERNAME, LOGIN_PASSWORD


@pytest.fixture
def login(get_driver):
    """登录后台，返回登录页对象"""
    page = BackendLoginPage(get_driver)
    page.open_url()
    page.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return page


@pytest.fixture
def task_page(get_driver, login):
    """打开任务管理页面，返回页面对象"""
    page = BackendTask(get_driver)
    page.open_url()
    return page


@allure.feature("运输任务管理模块")
class TestBkTask:

    @allure.story("页面打开")
    @allure.title("任务管理页面能正常打开")
    def test_task_page_open(self, get_driver, login):
        """任务管理页面能正常打开（新建任务按钮存在）"""
        page = BackendTask(get_driver)
        page.open_url()
        assert page.isElementExist(page.NEW_TASK_BTN), "任务页未加载，新建任务按钮不存在"

    @allure.story("新建任务弹窗")
    @allure.title("点击新建任务打开弹窗")
    def test_new_task_modal_open(self, task_page):
        """点击新建任务，弹窗打开"""
        task_page.click_new_task()
        assert task_page.is_modal_open(), "新建任务弹窗未打开"

    @allure.story("新建任务弹窗")
    @allure.title("点击取消关闭弹窗")
    def test_cancel_closes_modal(self, task_page):
        """点击取消，弹窗关闭"""
        task_page.click_new_task()
        assert task_page.is_modal_open()
        task_page.click_cancel()
        time.sleep(0.5)
        assert not task_page.is_modal_open(), "点击取消后弹窗未关闭"

    @allure.story("新建任务")
    @allure.title("完整新建任务-搜索-删除闭环")
    def test_create_task_success_and_cleanup(self, task_page):
        """完整新建任务 -> 搜索验证 -> 删除清理（数据自洽，不残留）"""
        task_page.click_new_task()
        task_page.create_task(cargo_type="金枕头榴莲", require_temp=-18.0,
                              plan_start="2026-10-11T08:00", plan_end="2026-10-11T20:00",
                              task_status="待出发", remark="pytest链路测试任务")
        toast = task_page.get_toast()
        assert toast == "添加成功", f"新建任务失败，提示: {toast}"

        # 列表刷新后取末行任务编号（新任务按主键序排在末尾）
        time.sleep(1)
        task_no = task_page.get_last_row_task_no()
        assert task_no, "未能获取新建任务编号"

        # 按任务编号搜索，应精确命中 1 行
        task_page.search(task_no)
        time.sleep(1)
        assert task_page.get_task_row_count() == 1, \
            f"搜索 {task_no} 应返回 1 行，实际 {task_page.get_task_row_count()} 行"

        # 删除该任务并验证
        task_page.delete_task_by_no(task_no)
        toast = task_page.get_toast()
        assert "删除成功" in toast, f"删除任务失败，提示: {toast}"

    @allure.story("新建任务")
    @allure.title("缺必填字段保存被拦截")
    def test_create_task_missing_required(self, task_page):
        """缺必填字段（只选货物类型）保存，前端应拦截并提示"""
        task_page.click_new_task()
        task_page.select_cargo_type("金枕头榴莲")
        task_page.click_save()
        toast = task_page.get_toast()
        assert "必填" in toast, f"缺少必填字段应提示必填，实际提示: {toast}"
        task_page.click_cancel()

    @allure.story("列表查询")
    @allure.title("搜索不存在的关键字返回 0 行")
    def test_search_no_result(self, task_page):
        """搜索不存在的关键字，列表应为 0 行"""
        task_page.search("ZZZ-不存在的任务")
        time.sleep(1)
        assert task_page.get_task_row_count() == 0, "搜索不存在的关键字应返回 0 行"

    @allure.story("列表查询")
    @allure.title("按状态筛选待出发，所有行状态一致")
    def test_filter_status_pending(self, task_page):
        """新建待出发任务后按状态筛选'待出发'，所有行状态一致并清理"""
        task_page.click_new_task()
        task_page.create_task(cargo_type="金枕头榴莲", require_temp=-18.0,
                              plan_start="2026-10-11T08:00", plan_end="2026-10-11T20:00",
                              task_status="待出发", remark="筛选测试任务")
        assert task_page.get_toast() == "添加成功"
        time.sleep(1)
        task_no = task_page.get_last_row_task_no()

        task_page.filter_status("待出发")
        time.sleep(1)
        statuses = task_page.get_row_status_texts()
        assert statuses, "筛选'待出发'后列表为空"
        assert all(s == "待出发" for s in statuses), f"存在非'待出发'状态行: {statuses}"

        task_page.waitForElementInvisible(task_page.TOAST_MSG)
        # 清理测试数据
        task_page.delete_task_by_no(task_no)
        toast = task_page.get_toast()
        assert "删除成功" in toast, f"清理失败，提示: {toast}"
