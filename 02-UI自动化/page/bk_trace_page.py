# -*- coding: utf-8 -*-
"""物流溯源页面 PO（任务下拉 + 节点类型筛选 + 时间线断言）

页面行为（trace.html 源码事实）：
- 选择任务后 @change 自动触发 queryTrace，无需点查询按钮
- 时间线容器 div.timeline，每条记录 div.timeline-item
- 任务下拉 option value = taskNo，文本 = "{taskNo} — {cargoType}"
"""
import time as _time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BackendTrace(BasePage):
    """物流溯源页面（后台 trace.html，Session 认证）"""

    URL = BASE_URL + "trace.html"

    TASK_SELECT = (By.XPATH, "//select[option[contains(text(),'请选择运输任务')]]")
    NODE_TYPE_FILTER = (By.XPATH, "//select[option[text()='全部节点']]")
    TIMELINE_ITEMS = (By.XPATH, "//div[contains(@class,'timeline-item')]")
    TIMELINE_TITLES = (By.XPATH, "//*[contains(@class,'timeline-title')]")
    TOAST_MSG = (By.XPATH, "//div[contains(@class,'toast')]/span")

    def open_url(self):
        self.driver.get(self.URL)

    def select_task_by_no(self, task_no):
        """按任务编号选下拉（value=taskNo，原生 Select 触发 @change 自动查询）"""
        self.select_dropdown_by_value(self.TASK_SELECT, task_no)

    def filter_node_type(self, text):
        """选择节点类型筛选（下拉本身不触发查询，需重选任务触发 queryTrace）"""
        self.select_dropdown(self.NODE_TYPE_FILTER, text)

    def requery(self, task_no):
        """重新触发查询：Vue @change 仅在值变化时触发，先切回占位项再选回目标任务"""
        self.select_dropdown_by_value(self.TASK_SELECT, "")
        self.select_dropdown_by_value(self.TASK_SELECT, task_no)

    def get_timeline_count(self):
        return len(self.findElements(self.TIMELINE_ITEMS))

    def get_timeline_titles(self):
        return [e.text.strip() for e in self.findElements(self.TIMELINE_TITLES)]

    def get_toast(self, timeout=8):
        end = _time.time() + timeout
        while _time.time() < end:
            try:
                t = self.findElement(self.TOAST_MSG).text.strip()
                if t:
                    return t
            except Exception:
                pass
            _time.sleep(0.2)
        return ""

    def task_options_loaded(self):
        """任务下拉是否有真实选项（跳过占位项）"""
        opts = self.findElements(
            (By.XPATH, "//select[option[contains(text(),'请选择运输任务')]]/option"))
        return any((o.get_attribute("value") or "").strip() for o in opts)
