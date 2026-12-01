from time import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL
from tools import Tools


class BackendLoginPage(BasePage):
    URL = BASE_URL

    USERNAME = (By.ID,"username")
    PWD = (By.ID,"password")
    LOGIN_BUTTON = (By.CLASS_NAME,"login-btn")

    LOGIN_SUCCESS_MSG = (By.XPATH,"//*[text()=' 退出登录 ']")

    def open_url(self):
        self.driver.get(self.URL)

    def input_username(self, username):
        self.input(self.USERNAME, username)
    def input_pwd(self, pwd):
        self.input(self.PWD, pwd)
    def click_loginbtn(self):
        self.click(self.LOGIN_BUTTON)

    def login(self, username, pwd):
        """完成后台登录：点击后等待跳转 index 并出现"退出登录"（确保 Session 已建立），
        避免后续用例立即导航时登录请求尚未完成导致 401 竞态"""
        self.input_username(username)
        self.input_pwd(pwd)
        self.click_loginbtn()
        self.waitForTextInElement(self.LOGIN_SUCCESS_MSG, "退出登录")

    def get_login_success(self):
        ele = self.findElement(self.LOGIN_SUCCESS_MSG)
        return ele


if __name__ == "__main__":
    page = BackendLoginPage(Tools.get_driver())
    page.open_url()
    page.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    print(page.get_login_success().text)
    page.driver.quit()
