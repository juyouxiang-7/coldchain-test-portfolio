# -*- coding: utf-8 -*-
"""角色管理 PO（role.html：Vue 弹窗 + 权限复选 + .toast）——P2 角色权限用例用"""
import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BkRolePage(BasePage):
    URL = BASE_URL + "role.html"

    NEW_BTN = (By.XPATH, "//button[contains(.,'新增角色')]")
    ROLE_NAME = (By.XPATH, "//label[contains(.,'角色名称')]/following-sibling::input")
    ROLE_DESC = (By.XPATH, "//label[contains(.,'角色描述')]/following-sibling::input")
    SAVE_BTN = (By.XPATH, "//button[contains(@class,'btn-primary') and contains(.,'保存')]")
    CANCEL_BTN = (By.XPATH, "//button[contains(@class,'btn-secondary') and contains(.,'取消')]")
    TOAST = (By.XPATH, "//div[contains(@class,'toast')]")
    ROLE_CARDS = (By.XPATH, "//*[contains(@class,'role') or contains(@class,'card')]")

    def open_url(self):
        self.driver.get(self.URL)

    def open_new_modal(self):
        self.click(self.NEW_BTN)
        self.waitForElementVisible(self.ROLE_NAME)

    def fill(self, name=None, desc=None):
        if name is not None:
            self.input(self.ROLE_NAME, name)
        if desc is not None:
            self.input(self.ROLE_DESC, desc)

    def check_permission(self, perm_code):
        """勾选指定权限码的复选框（label 文本含权限码）"""
        cb = self.findElement((By.XPATH,
            "//label[contains(@class,'perm-checkbox-item') and contains(.,'%s')]//input" % perm_code))
        if not cb.is_selected():
            self.driver.execute_script("arguments[0].click();", cb)

    def submit(self):
        self.click(self.SAVE_BTN)

    def cancel(self):
        self.click(self.CANCEL_BTN)

    def get_toast(self):
        self.waitForElementVisible(self.TOAST)
        return self.findElement(self.TOAST).text
