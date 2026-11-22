# -*- coding: utf-8 -*-
"""B 端操作审计页 PO（audit.html，F-06 审计可信度面）

页面结构（2026-11-22 实测）：
  - 筛选：fOperator（操作人，精确）+ fEndpoint（端点关键字，模糊）+ 查询/重置
  - 表格：ID / 操作人 / 端点 / 方法 / 参数摘要 / 结果码 / 时间
  - 空态：「暂无审计记录（写操作发生后自动记录）」
  - ⚠️ 无时间范围筛选控件，后端 /audit/list 亦无时间参数 → 时间范围检索
    不可达（RQ-06 需求确认项）
"""
import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BkAuditPage(BasePage):
    URL = BASE_URL + "audit.html"

    F_OPERATOR = (By.ID, "fOperator")
    F_START = (By.ID, "fStart")   # RQ-06① 时间范围控件
    F_END = (By.ID, "fEnd")
    F_ENDPOINT = (By.ID, "fEndpoint")
    QUERY_BTN = (By.XPATH, "//button[contains(.,'查询')]")
    RESET_BTN = (By.XPATH, "//button[contains(.,'重置')]")
    ROWS = (By.XPATH, "//tbody[@id='auditBody']/tr[td]")
    EMPTY_HINT = (By.XPATH, "//tbody[@id='auditBody']//td[contains(.,'暂无审计记录')]")

    def open_url(self):
        self.driver.get(self.URL)
        time.sleep(1.5)

    def set_time_range(self, start, end):
        """设置时间范围（yyyy-MM-dd）。date input 用 JS 赋值 + 触发 change，
        规避 send_keys 在某些 Chrome 版本对 date 控件的兼容问题"""
        for el_id, val in (("fStart", start), ("fEnd", end)):
            self.driver.execute_script(
                "var el=document.getElementById(arguments[0]);"
                "el.value=arguments[1];"
                "el.dispatchEvent(new Event('input',{bubbles:true}));"
                "el.dispatchEvent(new Event('change',{bubbles:true}));",
                el_id, val)
        time.sleep(0.2)

    def search(self, operator="", endpoint=""):
        """设置筛选条件并查询（清空后输入，避免上次条件残留）"""
        op = self.findElement(self.F_OPERATOR)
        op.clear()
        if operator:
            op.send_keys(operator)
        ep = self.findElement(self.F_ENDPOINT)
        ep.clear()
        if endpoint:
            ep.send_keys(endpoint)
        self.click(self.QUERY_BTN)
        time.sleep(1.2)

    def row_count(self):
        """JS 快速读行数（避免 XPath 全量遍历，8409 行场景快一个量级）"""
        return self.driver.execute_script(
            "return document.querySelectorAll('#auditBody tr td').length"
            " ? document.querySelectorAll('#auditBody tr').length : 0")

    def row_records(self, limit=None):
        """返回每行 dict：id/operator/endpoint/method/code；limit 只读前 N 行"""
        out = []
        rows = self.findElements(self.ROWS)
        if limit:
            rows = rows[:limit]
        for tr in rows:
            tds = tr.find_elements(By.TAG_NAME, "td")
            if len(tds) < 7:
                continue
            out.append({
                "id": tds[0].text.strip(),
                "operator": tds[1].text.strip(),
                "endpoint": tds[2].text.strip(),
                "method": tds[3].text.strip(),
                "code": tds[5].text.strip(),
            })
        return out

    def is_empty_state(self):
        return self.isElementExist(self.EMPTY_HINT)
