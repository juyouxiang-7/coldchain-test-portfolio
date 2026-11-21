# -*- coding: utf-8 -*-
"""H5 订单列表 + 订单详情 PO（m/orders.html / m/order-detail.html）

已知交互坑位（2026-11-21 实测）：
  1. 支付/取消均走原生 confirm() → 必须 alert.accept()，否则 UnexpectedAlertPresent
  2. 430px 视口下详情页底部按钮（取消订单/溯源入口）被固定 tabbar 遮挡
     → scrollIntoView + JS 点击兜底
"""
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from base.base_page import BasePage
from config import BASE_URL

ORDER_STATUS = ["待确认", "已确认", "运输中", "已签收", "已取消"]


class MOrderListPage(BasePage):
    URL = BASE_URL + "m/orders.html"

    SEARCH = (By.XPATH, "//input[@placeholder='搜索单号…']")
    ORDER_CARDS = (By.XPATH, "//div[@class='card'][.//span[contains(@style,'monospace')]]")
    EMPTY_ALL = (By.XPATH, "//div[@class='empty'][contains(.,'还没有订单')]")

    def open_url(self):
        self.driver.get(self.URL)

    def order_nos(self):
        out = []
        for c in self.findElements(self.ORDER_CARDS):
            out.append(c.find_element(By.XPATH, ".//span[contains(@style,'monospace')]").text)
        return out

    def card_status(self, order_no):
        return self._card(order_no).find_element(By.XPATH, ".//span[contains(@class,'tag')]").text

    def open_detail(self, order_no):
        self.click(self._card(order_no))
        WebDriverWait(self.driver, 15).until(lambda d: "order-detail" in d.current_url)
        return MOrderDetailPage(self.driver)

    def search(self, keyword):
        self.input(self.SEARCH, keyword)

    def _card(self, order_no):
        return self.findElement((By.XPATH,
            "//div[@class='card'][.//span[contains(@style,'monospace') and normalize-space(.)='%s']]"
            % order_no))


class MOrderDetailPage(BasePage):
    URL_PART = "m/order-detail.html"

    ORDER_NO = (By.XPATH, "//span[@class='label'][contains(.,'订单编号')]/following-sibling::span")
    STATUS_TAG = (By.XPATH, "//span[@class='label'][contains(.,'状态')]/following-sibling::span")
    PAY_BTN = (By.XPATH, "//button[contains(.,'立即支付')]")
    CANCEL_BTN = (By.XPATH, "//button[contains(.,'取消订单')]")
    TRACE_BTN = (By.XPATH, "//button[contains(.,'查看全链路溯源')]")
    TOAST = (By.XPATH, "//div[@class='toast']")

    def order_no(self):
        return self.findElement(self.ORDER_NO).text

    def status_text(self):
        return self.findElement(self.STATUS_TAG).text

    def _accept_confirm(self):
        """覆写原生 confirm 恒返回 true（模拟用户点确认）。
        原生对话框会阻塞 execute_script 且 chromedriver 收到下一条命令时会自动
        dismiss（confirm 返回 false）——预覆写是唯一稳定方案。"""
        self.driver.execute_script(
            "window.confirm = function(){ return true; }; window.alert = function(){};")

    def _click_occluded(self, locator):
        """底栏遮挡按钮：滚动进视野后 JS 点击（走真实事件冒泡，Vue @click 可触发）"""
        el = self.findElement(locator)
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
        self.driver.execute_script("arguments[0].click();", el)

    def pay(self):
        self._accept_confirm()
        self._click_occluded(self.PAY_BTN)
        # 支付成功后原地刷新详情（不跳转）

    def cancel(self):
        """取消成功后【原地刷新详情】（源码 cancelOrder 无跳转，跳转 setTimeout 属加载失败分支）；
        以详情页状态标签变「已取消」为完成信号"""
        self._accept_confirm()
        self._click_occluded(self.CANCEL_BTN)
        WebDriverWait(self.driver, 15).until(lambda d: d.find_elements(
            By.XPATH, "//span[@class='label'][contains(.,'状态')]/following-sibling::span[contains(@class,'tag') and contains(.,'已取消')]"))

    def to_trace(self):
        self._click_occluded(self.TRACE_BTN)
        WebDriverWait(self.driver, 15).until(lambda d: "m/trace.html" in d.current_url)

    def get_toast(self):
        return self.findElement(self.TOAST).text

    def has_pay_btn(self):
        return self.isElementExist(self.PAY_BTN)
