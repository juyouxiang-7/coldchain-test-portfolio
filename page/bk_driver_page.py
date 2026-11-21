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
    # ================= P2 表单校验追加（2026-11-21） =================
    NEW_DRIVER_BTN = (By.XPATH, "//button[contains(.,'新增司机')]")
    D_TOAST = (By.XPATH, "//div[contains(@style,'position:fixed') and contains(@style,'right:20px')]")

    def open_new_driver_modal(self):
        """点「新增司机」打开弹窗"""
        self.click(self.NEW_DRIVER_BTN)
        self.waitForElementVisible((By.ID, "modalDriverName"))

    def fill_new_driver(self, name=None, license=None, phone=None):
        """必填：姓名/驾驶证号/电话——传 None 保持为空（必填缺失场景）"""
        if name:
            self.input((By.ID, "modalDriverName"), name)
        if license:
            self.input((By.ID, "modalLicenseNo"), license)
        if phone:
            self.input((By.ID, "modalPhone"), phone)

    def submit_driver_modal(self):
        """弹窗主按钮：与 vehicle 弹窗同款 id（driver.html onclick=submitDriver）"""
        self.click((By.ID, "modalSubmitBtn"))

    def cancel_driver_modal(self):
        try:
            self.click((By.XPATH, "//button[contains(.,'取消')]"))
        except Exception:
            pass

    def get_driver_toast(self):
        self.waitForElementVisible(self.D_TOAST)
        return self.findElement(self.D_TOAST).text
