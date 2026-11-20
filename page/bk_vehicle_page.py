# -*- coding: utf-8 -*-
"""车辆管理页 PO（vehicle.html）—— test_08_binding 双向绑定套件用"""
from selenium.webdriver.common.by import By

from base.base_page import BasePage


class VehiclePage(BasePage):
    URL = "vehicle.html"

    BIND_BTN_IN_ROW = (By.XPATH, ".//button[@title='绑定司机']")
    BIND_SELECT = (By.ID, "bindDriverSelect")
    BIND_OK = (By.ID, "bindDriverOk")

    def goto(self, base_url):
        self.driver.get(base_url + self.URL)
        self.waitForElementPresence((By.ID, "vehicleTableBody"))
        return self

    def find_row(self, plate):
        xpath = ("//tbody[@id='vehicleTableBody']//tr"
                 f"[contains(., '{plate}')]")
        return self.waitForElementPresence((By.XPATH, xpath))

    def open_bind_modal(self, plate):
        """按车牌定位车辆行，点行内「绑定司机」按钮打开弹窗（绝对 xpath）"""
        btn = self.waitForElementClickable(
            ("xpath",
             f"//tbody[@id='vehicleTableBody']//tr[contains(., '{plate}')]//button[@title='绑定司机']"))
        self.driver.execute_script("arguments[0].click();", btn)
        self.waitForElementPresence(self.BIND_SELECT)
        return self

    def driver_options(self):
        """绑定弹窗中司机下拉的全部 option 文本（含首项「不绑定」）"""
        sel = self.waitForElementPresence(self.BIND_SELECT)
        return [o.text for o in sel.find_elements(By.TAG_NAME, "option")]

    def choose_driver(self, option_text):
        """按可见文本选择司机（''=不绑定（解绑当前司机））"""
        from selenium.webdriver.support.select import Select
        sel = self.waitForElementVisible(self.BIND_SELECT)
        Select(sel).select_by_visible_text(option_text)
        return self

    def confirm_bind(self):
        btn = self.waitForElementClickable(self.BIND_OK)
        self.driver.execute_script("arguments[0].click();", btn)
        return self
