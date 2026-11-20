# -*- coding: utf-8 -*-
"""司机管理页 PO（driver.html）—— test_08_binding 双向绑定套件用"""
from selenium.webdriver.common.by import By

from base.base_page import BasePage


class DriverPage(BasePage):
    URL = "driver.html"

    VEHICLE_SELECT = (By.ID, "modalVehiclePlate")
    SUBMIT_BTN = (By.ID, "modalSubmitBtn")
    MODAL = (By.ID, "driverModal")

    def goto(self, base_url):
        self.driver.get(base_url + self.URL)
        self.waitForElementPresence((By.ID, "driverTableBody"))
        return self

    def row_by_text(self, text):
        """按行内任意文本（姓名/车牌）定位司机行"""
        return self.waitForElementPresence(
            ("xpath", f"//tbody[@id='driverTableBody']//tr[contains(., '{text}')]"))

    def open_edit_modal(self, row_text):
        """按行文本定位司机行并点编辑按钮（绝对 xpath，规避相对定位兼容缺陷）"""
        btn = self.waitForElementClickable(
            ("xpath",
             f"//tbody[@id='driverTableBody']//tr[contains(., '{row_text}')]//button[contains(@onclick, 'editDriver')]"))
        self.driver.execute_script("arguments[0].click();", btn)
        self.waitForElementVisible(self.MODAL)
        return self

    def vehicle_options(self):
        """编辑弹窗中绑车下拉的全部 option 文本（含可用/不可绑标签）"""
        sel = self.waitForElementPresence(self.VEHICLE_SELECT)
        return [o.text for o in sel.find_elements(By.TAG_NAME, "option")]

    def choose_vehicle(self, option_text):
        """按可见文本选择车辆（'未分配'=解绑）"""
        from selenium.webdriver.support.select import Select
        sel = self.waitForElementVisible(self.VEHICLE_SELECT)
        Select(sel).select_by_visible_text(option_text)
        return self

    def confirm_update(self):
        btn = self.waitForElementClickable(self.SUBMIT_BTN)
        self.driver.execute_script("arguments[0].click();", btn)
        return self
