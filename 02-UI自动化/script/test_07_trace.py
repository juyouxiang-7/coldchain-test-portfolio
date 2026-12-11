# -*- coding: utf-8 -*-
"""物流溯源页面 UI 自动化测试（pytest + PO + allure）

关键认知（源码事实 TraceController）：
  1. 时间线由温度记录组装：title=location、按 location 关键词判定节点类型
     （口岸->通关查验 / 销地仓->已交付 / 冷链中心->仓库出库 / 其余->运输途中）
  2. 选择任务即自动查询（@change），筛选节点类型后需重选任务重新触发
  3. 前端 dedupeTraces() 合并「相邻 + 同标题 + 时间差 ≤120s」的记录，
     因此时间线条数 <= DB 温度记录数

前置：应用已启动，登录 admin/admin123；
     种子任务 TK-20260520-001 含 5 个站点温度记录（正向用），
     TK-20260531-001 含少量温度记录（勾稽用）。
"""
import os
import time

import allure
import pytest

from page.backend_login_page import BackendLoginPage
from page.bk_trace_page import BackendTrace
from config import LOGIN_USERNAME, LOGIN_PASSWORD

RICH_TASK = "TK-20260520-001"   # 正向任务：种子数据覆盖 5 个站点
EMPTY_TASK = "TK-20260531-001"  # 低记录任务：用于页面条数与 DB 记录数的区间勾稽


@pytest.fixture
def login(get_driver):
    page = BackendLoginPage(get_driver)
    page.open_url()
    page.login(LOGIN_USERNAME, LOGIN_PASSWORD)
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
    @allure.title("选任务自动查询：时间线完整呈现种子 5 站点")
    def test_trace_query_by_task(self, trace_page):
        """选种子任务自动触发查询 -> 时间线含 5 个种子站点 -> toast 查询成功

        断言维度是数据完整性，不是记录条数：时间线条数会随造数累积和数据清理变化，
        且前端会合并 2 分钟内的同标题节点，写死条数必然产生假失败。
        """
        trace_page.select_task_by_no(RICH_TASK)
        time.sleep(2)  # /trace/query + 时间线渲染
        count = trace_page.get_timeline_count()
        assert count > 0, f"时间线不应为空，实际 {count}"
        titles = trace_page.get_timeline_titles()
        # 种子 5 站点（db/03-基线数据/seed_baseline.sql）必须全部呈现
        expected = ["曼谷冷链中心", "清迈中转站", "清孔口岸", "磨憨口岸", "昆明销地仓"]
        missing = [s for s in expected if not any(s in t for t in titles)]
        assert not missing, \
            f"种子 5 站点应全在时间线，缺 {missing}，实际 {titles}"
        # BUG-49：location 为 NULL 的记录标题为空，允许存在，不计入站点断言
        non_empty = sum(1 for t in titles if t)
        assert non_empty >= len(expected), \
            f"时间线标题非空条数应 >= {len(expected)}，实际 {non_empty}/{count}"
        assert "查询成功" in trace_page.get_toast(), "未出现查询成功提示"

    @allure.story("溯源查询")
    @allure.title("节点类型筛选：通关查验只保留口岸类记录")
    def test_trace_filter_node_type(self, trace_page):
        """筛选'通关查验'（口岸类）重查 -> 数量 >0 且 < 全量"""
        trace_page.select_task_by_no(RICH_TASK)
        time.sleep(1.5)
        full = trace_page.get_timeline_count()
        assert full > 0, f"全量时间线不应为空，实际 {full}"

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
    @allure.title("低记录任务：页面时间线条数与 DB 记录数区间勾稽")
    def test_trace_empty_task(self, trace_page):
        """页面时间线条数与 DB 温度记录数勾稽：0 < 页面条数 <= DB 原始条数

        前端 dedupeTraces() 合并相邻同标题记录（间隔 ≤120s），页面条数可能少于 DB，
        因此用区间关系而非等值。
        """
        import pymysql
        conn = pymysql.connect(host='127.0.0.1', port=3306, user='root', password=os.getenv("DB_PASSWORD", ""),
                               database=os.getenv("DB_NAME", "transport_db"), charset='utf8mb4',
                               autocommit=True)
        try:
            with conn.cursor() as cur:
                # 前置：云端一次性库里该任务可能一条温度记录都没有（实测 db_count=0），
                # 「0 < 页面条数 <= DB 条数」的区间就没有下界，断言必然失败。
                # 幂等补 2 条（remark 打标，跑完删），本地库已有记录时不介入。
                cur.execute("select count(*) from temperature where task_id=%s", (EMPTY_TASK,))
                if cur.fetchone()[0] == 0:
                    for i in range(2):
                        cur.execute(
                            "insert into temperature (task_id,current_temp,min_temp,max_temp,"
                            "status,record_time,location,remark) values (%s,4,-2,10,1,"
                            "date_add(now(), interval %s minute),'曼谷冷链中心','TRACE-EMPTY-SEED')",
                            (EMPTY_TASK, i))
                cur.execute("select count(*) from temperature where task_id=%s", (EMPTY_TASK,))
                db_count = cur.fetchone()[0]

            trace_page.select_task_by_no(EMPTY_TASK)
            time.sleep(1.5)
            ui_count = trace_page.get_timeline_count()
            assert 0 < ui_count <= db_count, \
                f"时间线 {ui_count} 应在 (0, {db_count}] 区间（前端 2 分钟内同标题合并）"
        finally:
            with conn.cursor() as cur:
                cur.execute("delete from temperature where remark='TRACE-EMPTY-SEED'")
            conn.close()
