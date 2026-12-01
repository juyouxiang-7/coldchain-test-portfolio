from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BackendIndexPage(BasePage):
    """后台仪表盘"""
    URL = BASE_URL+"index.html"

    LOGOUT = (By.XPATH,"//*[text()=' 退出登录 ']")



    def open_url(self):
        self.driver.get(self.URL)

    def click_logout(self):
        self.click(self.LOGOUT)

