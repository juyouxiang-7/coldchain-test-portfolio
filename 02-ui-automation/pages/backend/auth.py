from .base import BackendPage
from playwright.sync_api import expect


class LoginPage(BackendPage):
    PATH = "/login.html"

    def set_timeout(self, ms=10000):
        self.page.set_default_timeout(ms)
        return self

    def me(self):
        """当前浏览器会话的 /api/me 权限载荷（走页面 cookie）"""
        return self.page.evaluate("() => fetch('/api/me').then(r => r.json())")

    def login(self, username, password):
        self.open()
        self.page.locator("#username").fill(username)
        self.page.locator("#password").fill(password)
        self.page.locator(".login-btn").click()
        self.page.wait_for_url("**/index.html", timeout=15000)
        return IndexPage(self.page).expect_logged_in()


class IndexPage(BackendPage):
    PATH = "/index.html"

    @property
    def logout_button(self):
        return self.page.get_by_role("button", name="退出登录")

    def expect_logged_in(self):
        expect(self.logout_button).to_be_visible()
        return self

    def logout(self):
        self.page.on("dialog", lambda d: d.accept())
        self.logout_button.click()
        self.page.wait_for_url("**/login.html", timeout=15000)

    def open_expect_login_redirect(self):
        """未登录访问首页：应被踢回登录页"""
        self.page.goto(self.PATH)
        self.page.wait_for_url("**/login.html", timeout=10000)
        return self

    def wait_dashboard(self):
        expect(self.page.locator(".stat-card").first).to_be_visible()
        expect(self.page.locator("#orderTrendChart canvas").first).to_be_visible(timeout=15000)
        return self

    def stat_card(self, label):
        return self.page.locator(".stat-card").filter(has_text=label).first

    def stat_card_text(self, label):
        return self.stat_card(label).inner_text()

    def stat_card_value(self, label):
        return self.stat_card(label).locator(".stat-value").inner_text().strip()

    def expect_charts_rendered(self):
        """看板两张图真实渲染：订单趋势 canvas 尺寸非零、异常分布 canvas 存在"""
        trend = self.page.locator("#orderTrendChart canvas").first
        expect(trend).to_be_visible()
        box = trend.bounding_box()
        assert box and box["width"] > 50 and box["height"] > 50, f"订单趋势图未渲染: {box}"
        assert self.page.locator("#abnormalChart canvas").count() >= 1, "异常分布图未渲染"
        return self
