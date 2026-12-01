# -*- coding: utf-8 -*-
"""
跨页面业务链路 UI 自动化测试（采购订单 -> 运输任务 -> 跨境通关 -> 温控监控）

覆盖核心业务闭环：
  1. 采购订单页新建采购单 -> 编辑确认（状态流转 0->1）
  2. 运输任务页新建任务，订单号下拉关联该采购单
  3. 跨境通关页新增通关，关联同一采购单（后端自动生成报关单号）
  4. 温控监控页录入温湿度记录，矩阵断言，UI 删除（自定义确认弹窗）
  5. 全程反向清理（数据自洽，不残留）

运行：pytest script/test_04_business_chain.py -v --alluredir report
前置：应用已启动（http://localhost:8084），登录 admin/admin123
"""
import http.cookiejar
import io
import json
import time
import urllib.request

import allure
import pytest

from page.backend_login_page import BackendLoginPage
from page.bk_purchase_page import BackendPurchase
from page.bk_task_page import BackendTask
from page.bk_customs_page import BackendCustoms
from page.bk_temperature_page import BackendTemperature
from config import LOGIN_USERNAME, LOGIN_PASSWORD


# ================= API 前置数据准备（给新建任务绑定车辆/路线） =================
# 说明：task 弹窗 UI 无车辆/路线控件（精简表单时移除），但温控录入需要任务有
# 车辆+路线才能联动出下拉选项，故用 API 做前置数据准备（UI 自动化允许这样做）。
# update 是动态 SQL（<if 非空才更新），只补 vehicleId/routeId 不会清空其他字段。

def _api_opener():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    req = urllib.request.Request(
        "http://localhost:8084/api/login",
        data=json.dumps({"username": "admin", "password": LOGIN_PASSWORD}).encode(),
        method="POST", headers={"Content-Type": "application/json"})
    op.open(req, timeout=8)
    return op


def _api_call(op, path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("http://localhost:8084" + path, data=data,
                                 method=method, headers={"Content-Type": "application/json"})
    return json.loads(op.open(req, timeout=8).read().decode())


def _api_get_task_id(op, task_no):
    data = _api_call(op, "/task/list")["data"] or []
    for t in data:
        if t.get("taskNo") == task_no:
            return t["id"]
    raise AssertionError("未找到任务 %s" % task_no)


def _api_bind_task_vehicle_route(op, task_no, vehicle_id=1, route_id=1, driver_id=1):
    """给任务补车辆/路线/司机（BUG-01 修复后 validateRefs 三者必填；
    真实数据：vehicle id=1 TH-12345，route id=1 含 5 节点，driver id=1 存在）"""
    tid = _api_get_task_id(op, task_no)
    resp = _api_call(op, "/task/update", "PUT",
                     {"id": tid, "vehicleId": vehicle_id, "routeId": route_id,
                      "driverId": driver_id})
    assert resp.get("code") == 200, "任务绑定车辆/路线/司机失败: %s" % resp.get("msg")


@pytest.fixture
def login(get_driver):
    """登录后台"""
    page = BackendLoginPage(get_driver)
    page.open_url()
    page.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return page


@allure.feature("跨页面业务链路")
class TestBusinessChain:

    @allure.story("采购单->任务闭环")
    @allure.title("完整链路：建采购单->确认->任务关联该订单号->双向清理")
    def test_full_business_chain(self, get_driver, login):
        """采购订单 -> 确认 -> 运输任务关联 -> 删除任务 -> 删除采购单"""
        po = BackendPurchase(get_driver)
        tp = BackendTask(get_driver)

        # ---- 1. 采购订单页：新建采购单（默认待确认）----
        po.open_url()
        po.click_new_order()
        order_no = po.create_order(remark="链路测试采购单")
        assert po.get_toast() == "添加成功", f"新建采购单失败: {po.get_toast()}"
        time.sleep(1)

        # ---- 2. 业务规则校验：未支付采购单确认被拒（先款后货；BUG-47 修复后可观测拒绝原因）----
        po.update_status_by_no(order_no, "已确认")
        toast = po.get_toast()
        assert "尚未支付" in toast, f"未支付采购单确认应被拒绝并提示原因，实际提示: {toast}"
        assert po.get_first_row_status() == "待确认", "被拒后采购单状态应仍为待确认"
        po.click_cancel()  # 保存失败分支弹窗不自动关闭，需手动取消

        # ---- 3. 运输任务页：新建任务并关联该订单号 ----
        tp.open_url()
        task_cnt_before = tp.get_task_row_count()  # 先记录任务列表行数
        tp.click_new_task()
        tp.create_task(order_no=order_no, cargo_type="金枕头榴莲", require_temp=-18.0,
                       plan_start="2026-10-13T08:00", plan_end="2026-10-13T20:00",
                       task_status="待出发", remark="链路测试任务")
        assert tp.get_toast() == "添加成功", f"新建任务失败: {tp.get_toast()}"
        time.sleep(1)

        # ---- 4. 断言：任务列表新增一行，且末行任务编号存在 ----
        assert tp.get_task_row_count() == task_cnt_before + 1, \
            f"任务行数应 +1（{task_cnt_before}->{task_cnt_before + 1}），实际 {tp.get_task_row_count()}"
        task_no = tp.get_last_row_task_no()
        assert task_no, "未能获取新建任务编号"

        # ---- 5. 清理：先删任务，再删采购单 ----
        tp.waitForElementInvisible(tp.TOAST_MSG)
        tp.delete_task_by_no(task_no)
        assert "删除成功" in tp.get_toast(), f"删除任务失败: {tp.get_toast()}"

        po.open_url()
        po.waitForElementInvisible(po.TOAST_MSG)
        po.delete_order_by_no(order_no)
        assert "删除成功" in po.get_toast(), f"删除采购单失败: {po.get_toast()}"

    @allure.story("上游数据驱动")
    @allure.title("新建采购单实时出现在任务弹窗订单号下拉")
    def test_task_order_no_dropdown_data_driven(self, get_driver, login):
        """验证任务弹窗订单号下拉由 /purchase/list 数据驱动：新建采购单即可在下拉选中"""
        po = BackendPurchase(get_driver)
        tp = BackendTask(get_driver)

        # 新建采购单（待确认即可，下拉为全量数据不过滤状态）
        po.open_url()
        po.click_new_order()
        order_no = po.create_order(remark="下拉联动测试")
        assert po.get_toast() == "添加成功", f"新建采购单失败: {po.get_toast()}"
        time.sleep(1)

        # 任务弹窗订单号下拉应能选中该订单号
        tp.open_url()
        tp.click_new_task()
        tp.select_order_no(order_no)
        tp.click_cancel()
        time.sleep(0.5)
        assert not tp.is_modal_open(), "点击取消后任务弹窗未关闭"

        # 清理采购单
        po.open_url()
        po.waitForElementInvisible(po.TOAST_MSG)
        po.delete_order_by_no(order_no)
        assert "删除成功" in po.get_toast(), f"清理采购单失败: {po.get_toast()}"

    @allure.story("采购单->任务->通关闭环")
    @allure.title("三跳完整链路：采购单确认->任务关联->跨境通关->编辑状态->反向清理")
    def test_full_chain_with_customs(self, get_driver, login):
        """采购订单 -> 确认 -> 运输任务关联 -> 跨境通关关联 -> 通关状态流转 -> 反向清理"""
        po = BackendPurchase(get_driver)
        tp = BackendTask(get_driver)
        cu = BackendCustoms(get_driver)

        # ---- 1. 采购订单：新建，并校验未支付确认被拒（先款后货）----
        po.open_url()
        po.click_new_order()
        order_no = po.create_order(remark="三跳链路采购单")
        assert po.get_toast() == "添加成功", f"新建采购单失败: {po.get_toast()}"
        time.sleep(1)
        po.update_status_by_no(order_no, "已确认")
        assert "尚未支付" in po.get_toast(), \
            f"未支付采购单确认应被拒绝，实际提示: {po.get_toast()}"
        po.click_cancel()  # 保存失败分支弹窗不自动关闭

        # ---- 2. 运输任务：关联该订单号 ----
        time.sleep(1)
        tp.open_url()
        tp.click_new_task()
        tp.create_task(order_no=order_no, cargo_type="金枕头榴莲", require_temp=-18.0,
                       plan_start="2026-10-13T08:00", plan_end="2026-10-13T20:00",
                       task_status="待出发", remark="三跳链路任务")
        assert tp.get_toast() == "添加成功", f"新建任务失败: {tp.get_toast()}"
        time.sleep(1)
        task_no = tp.get_last_row_task_no()
        assert task_no, "未能获取新建任务编号"

        # ---- 3. 跨境通关：订单号下拉关联同一采购单，新增通关记录 ----
        cu.open_url()
        cu.click_new_decl()
        cu.create_declaration(order_no=order_no, origin="泰国", port="磨憨口岸",
                              weight=12.5, value=20.0, remark="三跳链路通关")
        assert cu.get_toast() == "添加成功", f"新增通关失败: {cu.get_toast()}"
        time.sleep(1)
        decl_no = cu.get_decl_no_by_order_no(order_no)
        assert decl_no, "未能获取报关单号"

        # ---- 4. 通关状态流转：待申报 -> 已申报 ----
        # 先等「添加成功」提示消失，避免编辑保存后读到上一步的残留文案
        cu.waitForElementInvisible(cu.TOAST_MSG)
        cu.update_status_by_order_no(order_no, "已申报")
        assert cu.get_toast() == "修改成功", f"修改通关状态失败: {cu.get_toast()}"
        time.sleep(1)
        assert cu.get_status_by_order_no(order_no) == "已申报", \
            f"通关状态应为已申报，实际: {cu.get_status_by_order_no(order_no)}"

        # ---- 5. 反向清理：通关 -> 任务 -> 采购单 ----
        cu.waitForElementInvisible(cu.TOAST_MSG)
        del_toast = cu.delete_by_order_no(order_no)
        assert "删除成功" in del_toast, f"删除通关失败: {del_toast}"

        tp.open_url()
        tp.waitForElementInvisible(tp.TOAST_MSG)
        tp.delete_task_by_no(task_no)
        assert "删除成功" in tp.get_toast(), f"删除任务失败: {tp.get_toast()}"

        po.open_url()
        po.waitForElementInvisible(po.TOAST_MSG)
        po.delete_order_by_no(order_no)
        assert "删除成功" in po.get_toast(), f"删除采购单失败: {po.get_toast()}"
    @allure.story("采购单->任务->通关->温控闭环")
    @allure.title("四跳完整链路：采购单确认->任务->通关->温控录入/删除->反向清理")
    def test_full_chain_with_temperature(self, get_driver, login):
        """采购订单 -> 确认 -> 运输任务 -> 跨境通关 -> 温控录入/矩阵断言/UI删除 -> 反向清理"""
        po = BackendPurchase(get_driver)
        tp = BackendTask(get_driver)
        cu = BackendCustoms(get_driver)
        te = BackendTemperature(get_driver)

        # ---- 1. 采购订单：新建，并校验未支付确认被拒（先款后货）----
        po.open_url()
        po.click_new_order()
        order_no = po.create_order(remark="四跳链路采购单")
        assert po.get_toast() == "添加成功", f"新建采购单失败: {po.get_toast()}"
        time.sleep(1)
        po.update_status_by_no(order_no, "已确认")
        assert "尚未支付" in po.get_toast(), \
            f"未支付采购单确认应被拒绝，实际提示: {po.get_toast()}"
        po.click_cancel()  # 保存失败分支弹窗不自动关闭

        # ---- 2. 运输任务：关联该订单号 ----
        time.sleep(1)
        tp.open_url()
        tp.click_new_task()
        tp.create_task(order_no=order_no, cargo_type="金枕头榴莲", require_temp=-18.0,
                       plan_start="2026-10-13T08:00", plan_end="2026-10-13T20:00",
                       task_status="待出发", remark="四跳链路任务")
        assert tp.get_toast() == "添加成功", f"新建任务失败: {tp.get_toast()}"
        time.sleep(1)
        task_no = tp.get_last_row_task_no()
        assert task_no, "未能获取新建任务编号"

        # ---- 3. API 前置：任务绑定车辆+路线（温控录入依赖联动下拉，UI 无此控件） ----
        api = _api_opener()
        _api_bind_task_vehicle_route(api, task_no, vehicle_id=1, route_id=1)

        # ---- 4. 跨境通关：关联同一采购单 ----
        cu.open_url()
        cu.click_new_decl()
        cu.create_declaration(order_no=order_no, origin="泰国", port="磨憨口岸",
                              weight=12.5, value=20.0, remark="四跳链路通关")
        assert cu.get_toast() == "添加成功", f"新增通关失败: {cu.get_toast()}"
        time.sleep(1)
        assert cu.get_decl_no_by_order_no(order_no), "未能获取报关单号"

        # ---- 5. 温控监控：录入一条正常温湿度记录 ----
        te.open_url()
        time.sleep(1)  # 矩阵初始化需 fetch 多个接口
        te.click_open_add_modal()
        # 要求温度 -18 -> 范围 -20~-16，录 -18.0 判正常；湿度 90 在标准 75~95 内
        te.create_record(task_no, "金枕头榴莲", temp=-18.0, humidity=90.0, remark="四跳链路温湿度")
        toast = te.get_toast()
        assert "温湿度记录录入成功" in toast, f"温控录入失败: {toast}"

        # ---- 6. 矩阵断言：任务分组出现 + 正常单元格 ----
        time.sleep(1)
        assert te.is_task_section_exist(task_no), "矩阵未出现该任务分组"
        assert te.get_cell_count(task_no, "cell-normal") >= 1, "应至少有一个正常温控单元格"

        # ---- 7. 删除温控记录（UI：单元格 -> 详情弹窗 -> 删除 -> 自定义确认弹窗） ----
        te.delete_first_record(task_no)
        toast = te.get_toast()
        assert "删除成功" in toast, f"删除温控记录失败: {toast}"

        # ---- 8. 反向清理：任务 -> 通关 -> 采购单 ----
        tp.open_url()
        tp.waitForElementInvisible(tp.TOAST_MSG)
        tp.delete_task_by_no(task_no)
        assert "删除成功" in tp.get_toast(), f"删除任务失败: {tp.get_toast()}"

        cu.open_url()
        cu.waitForElementInvisible(cu.TOAST_MSG)
        del_toast = cu.delete_by_order_no(order_no)
        assert "删除成功" in del_toast, f"删除通关失败: {del_toast}"

        po.open_url()
        po.waitForElementInvisible(po.TOAST_MSG)
        po.delete_order_by_no(order_no)
        assert "删除成功" in po.get_toast(), f"删除采购单失败: {po.get_toast()}"
