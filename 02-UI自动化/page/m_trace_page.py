# -*- coding: utf-8 -*-
"""H5 溯源页 PO（m/trace.html：任务号查询 + 时间线 + 折线图）"""
from selenium.webdriver.common.by import By

from selenium.webdriver.support.ui import WebDriverWait

from base.base_page import BasePage
from config import BASE_URL


class MTracePage(BasePage):
    URL = BASE_URL + "m/trace.html"

    TASK_NO = (By.XPATH, "//div[@class='card']//input[contains(@placeholder,'T20')]")
    QUERY_BTN = (By.XPATH, "//button[contains(text(),'查')]")
    TOAST = (By.XPATH, "//div[@class='toast']")
    TIMELINE_NODES = (By.XPATH, "//div[contains(@class,'timeline')]//div[contains(@class,'node')]")
    CHART = (By.ID, "traceChart")
    NOT_FOUND = (By.XPATH, "//div[@class='empty'][contains(.,'未找到该任务或无权查看')]")

    def open_url(self):
        self.driver.get(self.URL)

    def open_with_task_no(self, task_no):
        self.driver.get(self.URL + "?taskNo=" + task_no)

    def query(self, task_no):
        self.input(self.TASK_NO, task_no)
        self.click(self.QUERY_BTN)

    def wait_result(self, timeout=15):
        """自动查询为异步 fetch：等时间线节点渲染或「未找到」出现（二选一即返回）"""
        WebDriverWait(self.driver, timeout).until(
            lambda d: len(d.find_elements(By.XPATH, "//div[contains(@class,'timeline')]//div[contains(@class,'node')]")) > 0
            or d.find_elements(By.XPATH, self.NOT_FOUND[1]))
        return self.timeline_count()

    def timeline_count(self):
        return len(self.findElements(self.TIMELINE_NODES))

    def has_chart(self, expect=None):
        """折线图 v-show：≥2 条记录时可见。
        expect=True：等最多 6s 直到可见；expect=False：等最多 6s 直到隐藏；
        expect=None：读当前状态（可能早于 Vue patch，慎用）"""
        from selenium.webdriver.support.ui import WebDriverWait
        if expect is None:
            return self.findElement(self.CHART).is_displayed()
        try:
            WebDriverWait(self.driver, 6).until(
                lambda d: self.findElement(self.CHART).is_displayed() == expect)
            return expect
        except Exception:
            return not expect

    def is_not_found(self):
        return self.isElementExist(self.NOT_FOUND)
