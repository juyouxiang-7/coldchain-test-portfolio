# -*- coding: utf-8 -*-
"""H5 司机工作台 PO（m/driver.html：任务筛选/详情弹层/出发到达/温湿度上报/消息中心）

已知交互坑位（2026-11-21 实测）：
  1. 越界温度二次确认走【页面内确认弹层】（#ca-ok/#ca-no），不是原生 confirm
  2. 详情弹层是底部抽屉（fixed bottom-sheet），操作按钮可能被视口裁剪 → JS 点击兜底
  3. 上报后弹层不关闭，仅清空温度输入
"""
import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL

TASK_STATUS = ["待出发", "运输中", "已完成", "已取消"]


class MDriverPage(BasePage):
    URL = BASE_URL + "m/driver.html"

    # 状态筛选
    FILTER_ALL = (By.XPATH, "//div[@class='card']//button[contains(.,'全部')]")
    FILTER_WAIT = (By.XPATH, "//div[@class='card']//button[contains(.,'待出发')]")
    FILTER_DOING = (By.XPATH, "//div[@class='card']//button[contains(.,'运输中')]")
    FILTER_DONE = (By.XPATH, "//div[@class='card']//button[contains(.,'已完成')]")
    # 任务卡片（taskNo 用 monospace 样式）
    TASK_CARDS = (By.XPATH, "//div[@class='card'][.//span[contains(@style,'monospace')]]")
    # 详情弹层（底部抽屉）：以圆角上边特征定位根节点（CSSOM 会把 font-weight:600
    # 规范化为 font-weight: 600，标题/tag 结构也不稳定，抽屉根最可靠）
    DETAIL_SHEET = (By.XPATH, "//div[contains(@style,'border-radius:14px 14px')] | "
                              "//div[contains(@style,'border-radius: 14px 14px')]")
    DETAIL_CLOSE = (By.XPATH, "//button[contains(.,'关闭')]")
    DEPART_BTN = (By.XPATH, "//button[contains(.,'确认出发')]")
    ARRIVE_BTN = (By.XPATH, "//button[contains(.,'确认到达')]")
    # 温控上报表单
    STATION_SELECT = (By.XPATH, "//label[contains(.,'当前站点')]/following-sibling::select")
    TEMP_INPUT = (By.XPATH, "//label[contains(.,'当前温度')]/following-sibling::input")
    HUMIDITY_INPUT = (By.XPATH, "//label[contains(.,'当前湿度')]/following-sibling::input")
    REPORT_BTN = (By.XPATH, "//button[contains(.,'上报温度')]")
    OUT_WARN = (By.XPATH, "//div[contains(.,'该温度越界')]")
    # 页面内确认弹层（H5-01）
    CONFIRM_OK = (By.ID, "ca-ok")
    CONFIRM_NO = (By.ID, "ca-no")
    # 消息中心
    # CSSOM 规范化：cursor:pointer → cursor: pointer（带空格），不能带冒号匹配
    MSG_BELL = (By.XPATH, "//span[contains(@style,'cursor') and contains(.,'🔔')]")
    # 红点数字是铃铛 span 的唯一子 span（background:#f44336 会被规范化为 rgb(...)，不能按颜色匹配）
    MSG_BADGE = (By.XPATH, "//span[contains(@style,'cursor') and contains(.,'🔔')]/span")
    MSG_PANEL = (By.XPATH, "//div[contains(text(),'消息中心')]")
    TOAST = (By.XPATH, "//div[@class='toast']")

    def open_url(self):
        self.driver.get(self.URL)

    # ===== 任务列表 =====
    def filter(self, status_text):
        locator = {"全部": self.FILTER_ALL, "待出发": self.FILTER_WAIT,
                   "运输中": self.FILTER_DOING, "已完成": self.FILTER_DONE}[status_text]
        self.click(locator)
        time.sleep(0.4)  # 前端 computed 即时过滤，短暂等待渲染

    def task_nos(self):
        return [c.find_element(By.XPATH, ".//span[contains(@style,'monospace')]").text
                for c in self.findElements(self.TASK_CARDS)]

    def card_tags(self, task_no):
        card = self.findElement((By.XPATH,
            "//div[@class='card'][.//span[contains(@style,'monospace') and normalize-space(.)='%s']]"
            % task_no))
        return card.text

    # ===== 详情弹层 =====
    def open_task(self, task_no):
        """点开任务详情弹层。卡片可能被固定底栏遮挡（430px 视口）→ JS 点击兜底"""
        card = self.findElement((By.XPATH,
            "//div[@class='card'][.//span[contains(@style,'monospace') and normalize-space(.)='%s']]"
            % task_no))
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", card)
        time.sleep(0.3)
        try:
            card.click()
        except Exception:
            self.driver.execute_script("arguments[0].click();", card)
        time.sleep(0.5)  # 弹层需拉取任务详情
        self.waitForElementVisible(self.DETAIL_SHEET)

    def close_detail(self):
        self.click(self.DETAIL_CLOSE)

    def _click_in_sheet(self, locator):
        """底部抽屉内按钮：滚动进视野 + JS 点击兜底"""
        el = self.findElement(locator)
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
        try:
            el.click()
        except Exception:
            self.driver.execute_script("arguments[0].click();", el)

    def depart(self):
        """确认出发：页面内确认弹层 → #ca-ok"""
        self._click_in_sheet(self.DEPART_BTN)
        self.click(self.CONFIRM_OK)
        time.sleep(0.8)  # toast + 弹层关闭 + 列表刷新

    def arrive(self):
        self._click_in_sheet(self.ARRIVE_BTN)
        self.click(self.CONFIRM_OK)
        time.sleep(0.8)

    # ===== 温控上报 =====
    def report_temp(self, temp, humidity=None, station_text=None, confirm_oor=False):
        """填写并提交温控上报。
        confirm_oor=True：温度越界时在页面内确认弹层点「确认」
        返回 toast 文本（上报后弹层不关闭，toast 可读）"""
        self.input(self.TEMP_INPUT, temp)
        if humidity is not None:
            self.input(self.HUMIDITY_INPUT, humidity)
        if station_text:
            sel = self.findElement(self.STATION_SELECT)
            opt = sel.find_element(By.XPATH,
                ".//option[contains(normalize-space(.),'%s')]" % station_text)
            self.click(opt)
        self._click_in_sheet(self.REPORT_BTN)
        if confirm_oor and self.isElementExist(self.OUT_WARN):
            self.click(self.CONFIRM_OK)
        self.waitForElementVisible(self.TOAST)
        return self.get_toast()

    def get_toast(self):
        return self.findElement(self.TOAST).text

    # ===== 消息中心 =====
    def unread_badge(self):
        """未读红点数字（异步加载，最多等 6s；无红点返回 None）"""
        from selenium.webdriver.support.ui import WebDriverWait
        try:
            el = WebDriverWait(self.driver, 6).until(
                lambda d: d.find_elements(*self.MSG_BADGE) or False)
            return el[0].text
        except Exception:
            return None

    def open_messages(self):
        self.click(self.MSG_BELL)
        self.waitForElementVisible(self.MSG_PANEL)
        time.sleep(0.4)
