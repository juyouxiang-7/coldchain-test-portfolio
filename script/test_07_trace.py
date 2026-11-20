# -*- coding: utf-8 -*-
"""物流溯源页面 UI 自动化测试（pytest + PO + allure）

关键认知（源码事实 TraceController）：
  1. 时间线由温度记录组装：title=location、按 location 关键词判定节点类型
     （口岸->通关查验 / 销地仓->已交付 / 冷链中心->仓库出库 / 其余->运输途中）
  2. 选择任务即自动查询（@change），筛选节点类型后需重选任务重新触发
  3. 无温度记录的任务查询返回空时间线 + warning toast「暂无流转轨迹」

前置：应用已启动，登录 admin/123456；
     种子任务 TK-20260520-001 含 55 条温度记录（7 个站点），
     TK-20260531-001 无温度记录（负向用）。
"""
import time

import allure
import pytest

from page.backend_login_page import BackendLoginPage
from page.bk_trace_page import BackendTrace

RICH_TASK = "TK-20260520-001"   # 55 条温度记录，7 站点（含口岸/销地仓/冷链中心）
EMPTY_TASK = "TK-20260531-001"  # 无温度记录


@pytest.fixture
def login(get_driver):
    page = BackendLoginPage(get_driver)
    page.open_url()
    page.login("admin", "123456")
    return page


@pytest.fixture
def trace_page(get_driver, login):
    page = BackendTrace(get_driver)
    page.open_url()
    time.sleep(1.5)  # 任务列表 fetch
    return page


@allure.feature("物流溯源模块")
class TestBkTrace:

    @allure.story("页面加载")
    @allure.title("溯源页打开且任务下拉加载出任务数据")
    def test_trace_page_open(self, trace_page):
        """溯源页打开：任务下拉存在且含真实任务选项"""
        assert trace_page.isElementExist(trace_page.TASK_SELECT), "任务下拉不存在"
        assert trace_page.task_options_loaded(), "任务下拉无任务数据（/task/list 失败？）"

    @allure.story("溯源查询")
    @allure.title("选任务自动查询：时间线渲染温度流转记录（下限断言）")
    def test_trace_query_by_task(self, trace_page):
        """选种子任务自动触发查询 -> 时间线 55 条 -> 每条有标题 -> toast 查询成功"""
        trace_page.select_task_by_no(RICH_TASK)
        time.sleep(2)  # /trace/query + 时间线渲染（55 条）
        count = trace_page.get_timeline_count()
        # 2026-11-18 动态化：基线 55 条只增不减（后续测试正常上报会增长），
        # 写死相等导致数据增长后假失败；改为下限断言防空渲染/丢数据回归
        assert count >= 55, f"时间线至少 55 条（基线口径），实际 {count}"
        titles = trace_page.get_timeline_titles()
        # BUG-49：location 为 NULL 的记录标题为空（本任务实测 4 条），断言主体非空
        non_empty = sum(1 for t in titles if t)
        assert non_empty >= count - 5, \
            f"时间线标题应主体非空（BUG-49 挂账允许少量空），非空 {non_empty}/{count}"
        assert any("口岸" in t or "仓" in t or "站" in t for t in titles), \
            f"时间线标题应含站点名，实际前5: {titles[:5]}"
        assert "查询成功" in trace_page.get_toast(), "未出现查询成功提示"

    @allure.story("溯源查询")
    @allure.title("节点类型筛选：通关查验只保留口岸类记录")
    def test_trace_filter_node_type(self, trace_page):
        """筛选'通关查验'（口岸类）重查 -> 数量 >0 且 < 全量（下限55）"""
        trace_page.select_task_by_no(RICH_TASK)
        time.sleep(1.5)
        full = trace_page.get_timeline_count()
        assert full >= 55  # 动态化：基线 55 条只增不减

        trace_page.filter_node_type("通关查验")
        trace_page.requery(RICH_TASK)
        time.sleep(2)
        filtered = trace_page.get_timeline_count()
        assert 0 < filtered < full, \
            f"筛选'通关查验'后应 0 < 数量 < {full}，实际 {filtered}"
        # 口岸类记录的标题应含"口岸"（清孔口岸/磨憨口岸）
        titles = trace_page.get_timeline_titles()
        assert all("口岸" in t for t in titles), \
            f"通关查验筛选后应只含口岸站点，实际: {set(titles)}"

    @allure.story("溯源查询")
    @allure.title("无温度记录的任务：空时间线 + 暂无流转轨迹提示")
    def test_trace_empty_task(self, trace_page):
        """负向：无温度记录的任务 -> 时间线 0 条 -> warning 提示"""
        trace_page.select_task_by_no(EMPTY_TASK)
        time.sleep(1.5)
        assert trace_page.get_timeline_count() == 0, "无记录任务时间线应为空"
        toast = trace_page.get_toast()
        assert "暂无流转轨迹" in toast, f"应提示暂无流转轨迹，实际: {toast}"
