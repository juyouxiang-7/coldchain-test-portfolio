# -*- coding: utf-8 -*-
"""H5 登录页 PO（m/login.html：四角色 Tab + 客户端登录/注册双模式）"""
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from base.base_page import BasePage
from config import BASE_URL

# 登录成功跳转目标（与 m/login.html home 映射一致）
ROLE_HOME = {"customer": "m/index.html", "driver": "m/driver.html",
             "supplier": "m/supplier.html", "customs": "m/customs.html"}


class MLoginPage(BasePage):
    URL = BASE_URL + "m/login.html"

    # 四角色 Tab（login.html tabs 容器）
    TAB_CUSTOMER = (By.XPATH, "//div[contains(@class,'tab') and normalize-space(.)='客户']")
    TAB_DRIVER = (By.XPATH, "//div[contains(@class,'tab') and normalize-space(.)='司机']")
    TAB_SUPPLIER = (By.XPATH, "//div[contains(@class,'tab') and normalize-space(.)='供应商']")
    TAB_CUSTOMS = (By.XPATH, "//div[contains(@class,'tab') and normalize-space(.)='通关']")
    # 客户端 登录/注册 子 Tab
    SUBTAB_LOGIN = (By.XPATH, "//div[contains(@class,'tab') and normalize-space(.)='登录']")
    SUBTAB_REGISTER = (By.XPATH, "//div[contains(@class,'tab') and normalize-space(.)='注册']")
    # 表单（card 内 label 定位）
    USERNAME = (By.XPATH, "//div[@class='card']//label[contains(.,'用户名')]/following-sibling::input")
    PASSWORD = (By.XPATH, "//div[@class='card']//label[contains(.,'密码')]/following-sibling::input")
    NICKNAME = (By.XPATH, "//div[@class='card']//label[contains(.,'昵称')]/following-sibling::input")
    SUBMIT = (By.XPATH, "//div[@class='card']//button[@class='btn']")
    # toast（api.js cToast 动态创建 div.toast）
    TOAST = (By.XPATH, "//div[@class='toast']")

    def open_url(self):
        self.driver.get(self.URL)

    def switch_role(self, role_text):
        locator = {"客户": self.TAB_CUSTOMER, "司机": self.TAB_DRIVER,
                   "供应商": self.TAB_SUPPLIER, "通关": self.TAB_CUSTOMS}[role_text]
        self.click(locator)

    def switch_mode(self, mode_text):
        self.click(self.SUBTAB_REGISTER if mode_text == "注册" else self.SUBTAB_LOGIN)

    def submit(self):
        self.click(self.SUBMIT)

    def fill(self, username, password, nickname=None):
        self.input(self.USERNAME, username)
        self.input(self.PASSWORD, password)
        if nickname is not None:
            self.input(self.NICKNAME, nickname)

    def login_customer(self, username, password):
        """客户端登录并等待跳转到下单页"""
        self.switch_role("客户")
        self.fill(username, password)
        self.submit()
        self.wait_redirect("m/index.html")

    def login_staff(self, role_text, username, password, expect_path):
        """司机/供应商/通关登录并等待跳转工作台"""
        self.switch_role(role_text)
        self.fill(username, password)
        self.submit()
        self.wait_redirect(expect_path)

    def register_customer(self, username, password, nickname=None):
        """客户端注册（页面内子 Tab），成功后自动切回登录模式。

        2026-11-28：注册成功的 toast「注册成功，请登录」正好压在「登录」按钮上，
        紧随其后的 submit 会抛 ElementClickInterceptedException。这里等 toast 消失再返回。
        """
        self.switch_role("客户")
        self.switch_mode("注册")
        self.fill(username, password, nickname)
        self.submit()
        # 注册成功 toast：注册成功，请登录（并切回登录模式）
        self.waitForTextInElement(self.TOAST, "注册成功")
        self.waitForElementInvisible(self.TOAST)   # 等遮挡消失，否则点登录被 toast 拦截

    def get_toast(self):
        return self.findElement(self.TOAST).text

    def wait_redirect(self, path_part, timeout=15):
        WebDriverWait(self.driver, timeout).until(
            lambda d: path_part in d.current_url)
