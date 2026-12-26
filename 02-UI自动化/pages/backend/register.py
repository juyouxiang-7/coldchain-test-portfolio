from .base import BackendPage
from playwright.sync_api import expect


class RegisterPage(BackendPage):
    PATH = "/register.html"

    def open(self):
        super().open()
        expect(self.page.locator("#username")).to_be_visible()
        return self

    def _fill(self, username, real_name, password, confirm):
        self.page.locator("#username").fill(username)
        self.page.locator("#realName").fill(real_name)
        self.page.locator("#password").fill(password)
        self.page.locator("#confirmPassword").fill(confirm)

    def try_register_invalid(self, username, real_name, password, confirm):
        """前端校验拦截：原生 alert，返回提示文案（页面不跳转、不发请求）"""
        dialogs = []
        self.page.once("dialog", lambda d: (dialogs.append(d.message), d.accept()))
        self._fill(username, real_name, password, confirm)
        self.page.locator(".register-btn").click()
        assert dialogs, "未弹出前端校验提示"
        return dialogs[0]

    def register(self, username, real_name, password, confirm):
        dialogs = []
        self.page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))
        self._fill(username, real_name, password, confirm)
        self.page.locator(".register-btn").click()
        self.page.wait_for_url("**/login.html", timeout=10000)
        return dialogs
