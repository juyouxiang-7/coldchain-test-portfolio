# -*- coding: utf-8 -*-
"""
温控监控页异常专项 UI 自动化测试

判定机制（源码事实）：
  1. 后端 judgeStatus：currentTemp ∈ [minTemp, maxTemp]（要求温度 ±2°C）-> status=1 正常，否则 status=0 异常
  2. 矩阵单元格只看温度：status=1 -> cell-normal(✅)，status=0 -> cell-abnormal(⚠️)
  3. 顶部统计卡片 statAbnormal 也只按 status=0 计数
  4. 湿度异常由前端 getAbnormalType 判定（超出货物湿度标准），只在"异常分析弹窗"体现，
     矩阵单元格不会变红 —— 这是测试设计的关键认知点
  5. 详情弹窗 badge：✅ 正常 / ⚠️ 异常；保存修改会触发后端重算状态

用例矩阵（金枕头榴莲：要求温度 -18°C -> 正常范围 [-20, -16]，湿度标准 75~95）：
  温度偏高 -10   -> cell-abnormal + statAbnormal+1 + 温度异常 + 🔥温度偏高
  温度偏低 -22   -> cell-abnormal + ❄️温度偏低
  边界值    -20/-16 正常；-15.9/-20.1 异常（BVA 边界值分析）
  湿度异常  -18+湿度50 -> 矩阵仍正常，异常分析弹窗显示 湿度异常 + 🏜️湿度过低
  编辑修复  异常 -10 改为 -18 -> 保存后后端重算为正常

运行：pytest script/test_05_temperature.py -v
前置：应用已启动，登录 admin/admin123；模块 fixture 自建任务并绑定车辆/路线
"""
import http.cookiejar
import json
import time
import urllib.request

import allure
import pytest

from page.backend_login_page import BackendLoginPage
from page.bk_task_page import BackendTask
from page.bk_temperature_page import BackendTemperature
from config import LOGIN_USERNAME, LOGIN_PASSWORD


# ================= API 前置数据准备（与 test_04 同源，后续可抽公共模块） =================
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


def _api_bind_task_vehicle_route(op, task_no, vehicle_id=1, route_id=1, driver_id=1):
    """给任务补车辆/路线/司机（BUG-01 修复后三者均为必填，validateRefs 校验；
    温控录入依赖联动下拉；动态 SQL 只更新非空字段）"""
    data = _api_call(op, "/task/list")["data"] or []
    tid = next((t["id"] for t in data if t.get("taskNo") == task_no), None)
    assert tid, "未找到任务 %s" % task_no
    resp = _api_call(op, "/task/update", "PUT",
                     {"id": tid, "vehicleId": vehicle_id, "routeId": route_id,
                      "driverId": driver_id})
    assert resp.get("code") == 200, "任务绑定车辆/路线/司机失败: %s" % resp.get("msg")


# 货物/温控参数（金枕头榴莲）
CARGO = "金枕头榴莲"
REQ_TEMP = -18.0
MIN_T, MAX_T = -20.0, -16.0
HUMIDITY_MIN, HUMIDITY_MAX = 75, 95
# 路线1（曼谷→磨憨→昆明）的 5 个站点，各用例用不同站点互不冲突
NODE_A, NODE_B, NODE_C, NODE_D, NODE_E = \
    "曼谷冷链中心", "清迈中转站", "清孔口岸", "磨憨口岸", "昆明销地仓"


@pytest.fixture(scope="module")
def abnormal_task():
    """模块级：自建独立 driver 建温控异常测试任务并绑定车辆/路线，模块结束删任务。

    不能依赖 function 级的 get_driver（ScopeMismatch），故在 fixture 内部自建 driver。
    """
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    opt = Options()
    opt.add_argument("--start-maximized")
    opt.add_argument("--no-proxy-server")
    opt.add_experimental_option("excludeSwitches", ["enable-logging"])
    driver = webdriver.Chrome(options=opt)
    # 不调 implicitly_wait：chromedriver 156 SET_TIMEOUTS 缺陷会污染会话（见 conftest）
    try:
        BackendLoginPage(driver).open_url()
        BackendLoginPage(driver).login(LOGIN_USERNAME, LOGIN_PASSWORD)

        tp = BackendTask(driver)
        tp.open_url()
        tp.click_new_task()
        tp.create_task(cargo_type=CARGO, require_temp=REQ_TEMP,
                       plan_start="2026-10-14T08:00", plan_end="2026-10-14T20:00",
                       task_status="待出发", remark="异常测试任务")
        assert tp.get_toast() == "添加成功", f"新建任务失败: {tp.get_toast()}"
        time.sleep(1)
        task_no = tp.get_last_row_task_no()
        assert task_no, "未能获取新建任务编号"
        _api_bind_task_vehicle_route(_api_opener(), task_no, vehicle_id=1, route_id=1)

        yield task_no

        tp.open_url()
        tp.waitForElementInvisible(tp.TOAST_MSG)
        tp.delete_task_by_no(task_no)
        # 删除结果用 API 验证（toast 读取存在渲染时序偶发，teardown 不依赖它）
        _op = _api_opener()
        _after = _api_call(_op, "/task/list")["data"] or []
        assert all(t.get("taskNo") != task_no for t in _after), "清理测试任务失败"
    finally:
        driver.quit()


@pytest.fixture
def login(get_driver):
    """登录后台"""
    page = BackendLoginPage(get_driver)
    page.open_url()
    page.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return page


def _open_te(get_driver, login):
    te = BackendTemperature(get_driver)
    te.open_url()
    time.sleep(1)  # 矩阵初始化需 fetch 多个接口
    return te


@allure.story("温控异常判定")
@allure.title("温度偏高 -> 异常单元格/统计+1/异常分析补救")
class TestTemperatureAbnormal:
    def test_temp_abnormal_high(self, get_driver, login, abnormal_task):
        """录 -10°C（> 上限 -16）-> 矩阵异常单元格 + 统计+1 + 详情badge异常 + 🔥温度偏高"""
        te = _open_te(get_driver, login)
        before = te.get_stat_abnormal()

        te.click_open_add_modal()
        te.create_record_at(abnormal_task, CARGO, NODE_A, temp=-10.0, humidity=90.0,
                            remark="偏高异常")
        assert "温湿度记录录入成功" in te.get_toast(), f"录入失败: {te.get_toast()}"
        time.sleep(1)

        assert te.get_cell_count(abnormal_task, "cell-abnormal") >= 1, "矩阵应出现异常单元格"
        assert te.get_stat_abnormal() == before + 1, "异常记录统计应 +1"

        te.open_detail_by_temp(abnormal_task, -10.0)
        assert "异常" in te.get_detail_badge(), f"详情应显示异常，实际: {te.get_detail_badge()}"

        te.open_url(); time.sleep(1)
        te.input_filter_task_no(abnormal_task)
        time.sleep(0.5)
        te.click_abnormal_analysis()
        assert te.is_abnormal_modal_open(), "异常分析弹窗未打开"
        assert te.get_mini_stat("temp") >= 1, "温度异常计数应 ≥1"
        assert te.is_remedy_category_exist("温度偏高"), "应有'温度偏高'补救建议"

        te.delete_record_at(abnormal_task, -10.0)
        assert "删除成功" in te.get_toast(), f"清理失败: {te.get_toast()}"

    @allure.title("温度偏低 -> 异常单元格 + ❄️温度偏低补救")
    def test_temp_abnormal_low(self, get_driver, login, abnormal_task):
        """录 -22°C（< 下限 -20）-> 异常单元格 + 温度偏低补救"""
        te = _open_te(get_driver, login)
        te.click_open_add_modal()
        te.create_record_at(abnormal_task, CARGO, NODE_B, temp=-22.0, humidity=90.0,
                            remark="偏低异常")
        assert "温湿度记录录入成功" in te.get_toast(), f"录入失败: {te.get_toast()}"
        time.sleep(1)

        assert te.get_cell_count(abnormal_task, "cell-abnormal") == 1, "矩阵应出现 1 个异常单元格"

        te.open_url(); time.sleep(1)
        te.input_filter_task_no(abnormal_task)
        time.sleep(0.5)
        te.click_abnormal_analysis()
        assert te.is_remedy_category_exist("温度偏低"), "应有'温度偏低'补救建议"

        te.delete_record_at(abnormal_task, -22.0)
        assert "删除成功" in te.get_toast(), f"清理失败: {te.get_toast()}"

    @allure.title("边界值测试：±边界内正常、边界外异常（BVA）")
    def test_temp_boundary(self, get_driver, login, abnormal_task):
        """边界值分析：min/max 含边界 -> 正常；边界外 0.1°C -> 异常（同一站点串行）"""
        cases = [(-20.0, 1, "正常"), (-16.0, 1, "正常"),
                 (-15.9, 0, "异常"), (-20.1, 0, "异常")]  # (温度, 期望status, 说明)
        te = _open_te(get_driver, login)
        for temp, expect_status, desc in cases:
            te.click_open_add_modal()
            te.create_record_at(abnormal_task, CARGO, NODE_C, temp=temp, humidity=90.0,
                                remark="边界值:%s" % desc)
            assert "温湿度记录录入成功" in te.get_toast(), f"录入 {temp} 失败: {te.get_toast()}"
            time.sleep(1)
            if expect_status == 1:
                assert te.get_cell_count(abnormal_task, "cell-normal") == 1, \
                    f"{temp}°C 应判正常（{desc}）"
                assert te.get_cell_count(abnormal_task, "cell-abnormal") == 0
            else:
                assert te.get_cell_count(abnormal_task, "cell-abnormal") == 1, \
                    f"{temp}°C 应判异常（{desc}）"
                assert te.get_cell_count(abnormal_task, "cell-normal") == 0
            te.delete_record_at(abnormal_task, temp)
            assert "删除成功" in te.get_toast(), f"清理 {temp} 记录失败"

    @allure.title("湿度异常（温度正常）-> 矩阵仍正常，异常分析弹窗显示湿度异常")
    def test_humidity_abnormal(self, get_driver, login, abnormal_task):
        """温度 -18 正常 + 湿度 50（<75）-> 矩阵正常（关键认知），异常分析弹窗统计湿度异常"""
        te = _open_te(get_driver, login)
        before = te.get_stat_abnormal()

        te.click_open_add_modal()
        te.create_record_at(abnormal_task, CARGO, NODE_D, temp=-18.0, humidity=50.0,
                            remark="湿度偏低异常")
        assert "温湿度记录录入成功" in te.get_toast(), f"录入失败: {te.get_toast()}"
        time.sleep(1)

        # 矩阵只按温度判状态：湿度异常不改变单元格颜色
        assert te.get_cell_count(abnormal_task, "cell-normal") == 1, "温度正常应显示正常单元格"
        assert te.get_cell_count(abnormal_task, "cell-abnormal") == 0, "湿度异常不应变红"
        assert te.get_stat_abnormal() == before, "湿度异常不计入异常统计"

        te.open_detail_by_temp(abnormal_task, -18.0)
        assert "正常" in te.get_detail_badge(), "详情应显示正常（温度未越界）"

        te.open_url(); time.sleep(1)
        te.input_filter_task_no(abnormal_task)
        time.sleep(0.5)
        te.click_abnormal_analysis()
        assert te.get_mini_stat("humidity") >= 1, "湿度异常计数应 ≥1"
        assert te.is_remedy_category_exist("湿度过低"), "应有'湿度过低'补救建议"

        te.delete_record_at(abnormal_task, -18.0)
        assert "删除成功" in te.get_toast(), f"清理失败: {te.get_toast()}"

    @allure.title("编辑温度触发后端重算：异常 -10 改 -18 恢复正常")
    def test_edit_restores_normal(self, get_driver, login, abnormal_task):
        """详情弹窗把异常温度改为正常 -> 保存 -> 后端重算状态，矩阵恢复正常单元格"""
        te = _open_te(get_driver, login)

        te.click_open_add_modal()
        te.create_record_at(abnormal_task, CARGO, NODE_E, temp=-10.0, humidity=90.0,
                            remark="编辑修复测试")
        assert "温湿度记录录入成功" in te.get_toast(), f"录入失败: {te.get_toast()}"
        time.sleep(1)
        assert te.get_cell_count(abnormal_task, "cell-abnormal") == 1, "初始应异常"

        te.open_detail_by_temp(abnormal_task, -10.0)
        assert "异常" in te.get_detail_badge()
        te.edit_temp_and_save(-18.0)
        assert "修改成功" in te.get_toast(), f"修改失败: {te.get_toast()}"
        time.sleep(1)

        assert te.get_cell_count(abnormal_task, "cell-normal") == 1, "修复后应恢复正常单元格"
        assert te.get_cell_count(abnormal_task, "cell-abnormal") == 0, "不应再有异常单元格"

        te.delete_record_at(abnormal_task, -18.0)
        assert "删除成功" in te.get_toast(), f"清理失败: {te.get_toast()}"
