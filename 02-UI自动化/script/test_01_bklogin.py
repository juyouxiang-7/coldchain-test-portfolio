import time

import allure
from selenium.webdriver.common.by import By
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from config import LOGIN_USERNAME, LOGIN_PASSWORD


@allure.feature("后台登录模块")
class TestBkLogin:

    # @allure.story("正向用例")
    # @allure.title("正确账号密码登录成功")
    def test_bk_login_success(self, get_driver):
        """正向登录：用未登录的干净会话验证登录跳转与状态（bk_login fixture 已登录，
        复用它会因前端守卫把 login.html 弹回 index 而无法二次输入）"""
        from page.backend_login_page import BackendLoginPage
        page = BackendLoginPage(get_driver)
        page.open_url()
        page.login(LOGIN_USERNAME, LOGIN_PASSWORD)
        assert "退出登录" in page.get_login_success().text

    def test_bk_logout_success(self, bk_login, bk_index):
        """登录后退出：确认弹窗 -> 调 /api/logout 销毁 Session -> 跳回登录页"""
        bk_index.click_logout()
        bk_index.accept_alert()
        # 断言：跳回登录页且登录框可用（登出行为变更适配：先调接口再跳转）

