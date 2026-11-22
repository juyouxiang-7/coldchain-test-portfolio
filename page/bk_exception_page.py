# -*- coding: utf-8 -*-
"""B 端异常处置页 PO（exception.html，F-01 告警处置闭环 UI 面）

页面结构（2026-11-22 实测）：
  - 筛选：statusFilter（0未处理/1处理中/2已处理）+ typeFilter（派生自真实数据）+ 刷新
  - 表格：ID / 任务（#id）/ 类型 / 描述 / 状态 / 处理人 / 发生时间 / 操作
  - 处置：openProcess(id) → 弹窗（procStatus 目标状态按 LEGAL_TRANSITIONS 生成、
    procResult 处理结果、procSubmit 提交处理）；状态 2 必须填结果
  - 状态文案：0 未处理 / 1 处理中 / 2 已处理
"""
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from base.base_page import BasePage
from config import BASE_URL

STATUS_TEXT = {0: "未处理", 1: "处理中", 2: "已处理"}


class BkExceptionPage(BasePage):
    URL = BASE_URL + "exception.html"

    STATUS_FILTER = (By.ID, "statusFilter")
    TYPE_FILTER = (By.ID, "typeFilter")
    REFRESH_BTN = (By.XPATH, "//button[contains(.,'刷新')]")
    ROWS = (By.XPATH, "//tbody[@id='exceptionBody']/tr[td]")
    EMPTY_HINT = (By.XPATH, "//tbody[@id='exceptionBody']//td[contains(.,'暂无符合条件')]")
    # 处置弹窗
    PROC_STATUS = (By.ID, "procStatus")
    PROC_RESULT = (By.ID, "procResult")
    PROC_SUBMIT = (By.ID, "procSubmit")

    def open_url(self):
        self.driver.get(self.URL)
        time.sleep(1.8)

    def refresh(self):
        """刷新列表。toast（z-index 9999，右上角）会遮挡刷新按钮 → JS 点击兜底，
        并等 toast 自然消失（2.7s）后返回，避免后续断言读到旧 toast"""
        btn = self.findElement(self.REFRESH_BTN)
        self.driver.execute_script("arguments[0].click();", btn)
        time.sleep(1.2)
        WebDriverWait(self.driver, 5).until(
            lambda d: not [t for t in d.find_elements(
                By.XPATH, "//div[contains(@style,'position: fixed') and contains(@style,'z-index: 9999')]")
                if t.is_displayed()])

    def row_records(self):
        """返回每行 dict：id/task/type/desc/status/handler"""
        out = []
        for tr in self.findElements(self.ROWS):
            tds = tr.find_elements(By.TAG_NAME, "td")
            if len(tds) < 7:
                continue
            out.append({
                "id": tds[0].text.strip(),
                "task": tds[1].text.strip(),
                "type": tds[2].text.strip(),
                "desc": tds[3].text.strip(),
                "status": tds[4].text.strip(),
                "handler": tds[5].text.strip(),
            })
        return out

    def find_row(self, exception_id):
        """按 DB 主键定位行（id 列精确匹配）"""
        for r in self.row_records():
            if r["id"] == str(exception_id):
                return r
        return None

    def open_process(self, exception_id):
        """点该行「查看 / 处理」打开处置弹窗"""
        btn = self.findElement((By.XPATH,
            "//tbody[@id='exceptionBody']/tr[td[1][normalize-space(.)='%s']]"
            "//button[contains(.,'处理')]" % exception_id))
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
        try:
            btn.click()
        except Exception:
            self.driver.execute_script("arguments[0].click();", btn)
        WebDriverWait(self.driver, 10).until(
            lambda d: d.find_element(By.ID, "processModal").is_displayed())

    def submit_process(self, target_status, result_text):
        """选目标状态 + 填结果 + 提交；等弹窗关闭"""
        sel = self.findElement(self.PROC_STATUS)
        sel.find_element(By.XPATH, "./option[@value='%d']" % target_status).click()
        ta = self.findElement(self.PROC_RESULT)
        ta.clear()
        ta.send_keys(result_text)
        self.click(self.PROC_SUBMIT)
        WebDriverWait(self.driver, 12).until(
            lambda d: not d.find_element(By.ID, "processModal").is_displayed())
        time.sleep(1)
