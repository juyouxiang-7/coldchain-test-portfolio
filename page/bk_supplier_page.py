# -*- coding: utf-8 -*-
"""供应商管理 PO（supplier.html：Vue 弹窗 + .toast）——P2 表单校验用"""
import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BkSupplierPage(BasePage):
    URL = BASE_URL + "supplier.html"

    NEW_BTN = (By.XPATH, "//button[contains(.,'新增供应商')]")
    SUPPLIER_NAME = (By.XPATH, "//label[contains(.,'供应商名称')]/following-sibling::input")
    CONTACT = (By.XPATH, "//label[contains(.,'联系人')]/following-sibling::input")
    PHONE = (By.XPATH, "//label[contains(.,'联系电话')]/following-sibling::input")
    SAVE_BTN = (By.XPATH, "//button[contains(@class,'btn-primary') and contains(.,'保存')]")
    CANCEL_BTN = (By.XPATH, "//button[contains(@class,'btn-secondary') and contains(.,'取消')]")
    TOAST = (By.XPATH, "//div[contains(@class,'toast')]")
    ROWS = (By.XPATH, "//tbody/tr")

    def open_url(self):
        self.driver.get(self.URL)

    def open_new_modal(self):
        self.click(self.NEW_BTN)
        self.waitForElementVisible(self.SUPPLIER_NAME)

    def fill(self, name=None, contact=None, phone=None):
        if name is not None:
            self.input(self.SUPPLIER_NAME, name)
        if contact is not None:
            self.input(self.CONTACT, contact)
        if phone is not None:
            self.input(self.PHONE, phone)

    def submit(self):
        self.click(self.SAVE_BTN)

    def cancel(self):
        self.click(self.CANCEL_BTN)

    def get_toast(self):
        self.waitForElementVisible(self.TOAST)
        return self.findElement(self.TOAST).text

    def row_count(self):
        return len(self.findElements(self.ROWS))
