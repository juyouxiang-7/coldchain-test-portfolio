# -*- coding: utf-8 -*-
"""运输路线管理 PO（route.html：Vue 弹窗 + .toast）——P2 表单校验用"""
import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BkRoutePage(BasePage):
    URL = BASE_URL + "route.html"

    NEW_BTN = (By.XPATH, "//button[contains(.,'新增路线')]")
    ROUTE_NAME = (By.XPATH, "//label[contains(.,'路线名称')]/following-sibling::input")
    START_POINT = (By.XPATH, "//label[contains(.,'起点')]/following-sibling::input")
    END_POINT = (By.XPATH, "//label[contains(.,'终点')]/following-sibling::input")
    SAVE_BTN = (By.XPATH, "//button[contains(@class,'btn-primary') and contains(.,'保存')]")
    CANCEL_BTN = (By.XPATH, "//button[contains(@class,'btn-secondary') and contains(.,'取消')]")
    TOAST = (By.XPATH, "//div[contains(@class,'toast')]")
    ROWS = (By.XPATH, "//tbody/tr")

    def open_url(self):
        self.driver.get(self.URL)

    def open_new_modal(self):
        self.click(self.NEW_BTN)
        self.waitForElementVisible(self.ROUTE_NAME)

    def fill(self, name=None, start=None, end=None):
        if name is not None:
            self.input(self.ROUTE_NAME, name)
        if start is not None:
            self.input(self.START_POINT, start)
        if end is not None:
            self.input(self.END_POINT, end)

    def submit(self):
        self.click(self.SAVE_BTN)

    def cancel(self):
        self.click(self.CANCEL_BTN)

    def get_toast(self):
        self.waitForElementVisible(self.TOAST)
        return self.findElement(self.TOAST).text

    def row_count(self):
        return len(self.findElements(self.ROWS))
