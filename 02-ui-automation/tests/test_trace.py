import uuid

from playwright.sync_api import expect

from pages.backend import TaskPage, TemperaturePage, TracePage

from utils import queries as Q
from utils.seed import cleanup_task_cascade

def test_trace_timeline_and_node_filter(admin_page):
    remark = f"PW-TRACE-{uuid.uuid4().hex[:8]}"
    try:
        TaskPage(admin_page).open().create_task(remark)
        task = Q.task_brief_by_remark(remark)
        assert task, "任务未落库"
        TemperaturePage(admin_page).open().add_record(
            task["id"], -18.0, 80.0, remark="PW冒烟-溯源节点")

        temps = Q.temperature_locations(task['task_no'])
        assert len(temps) == 1, f"应有 1 条温控记录: {temps}"
        node = temps[0]["location"]

        tp = TracePage(admin_page).open()
        tp.select_task(task["task_no"])
        expect(tp.timeline()).to_have_count(len(temps))
        assert node in tp.titles(), f"时间线应含站点 {node}: {tp.titles()}"
        tp.expect_success_dot()

        # 线路 1 首站为「曼谷冷链中心」→ 归类仓库出库(warehouse)；按「通关查验」筛选应清空
        tp.filter_by_node_type("warehouse")
        expect(tp.timeline()).to_have_count(len(temps))
        tp.filter_by_node_type("customs")
        expect(tp.timeline()).to_have_count(0)
        tp.expect_empty("暂无流转轨迹")
    finally:
        cleanup_task_cascade(remark)
