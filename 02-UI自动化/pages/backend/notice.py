from .base import BackendPage
import re

from playwright.sync_api import expect


class NoticePage(BackendPage):
    PATH = "/notice.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="全部", exact=True)).to_be_visible()
        return self

    def card(self, title):
        return self.page.locator(".notice-card").filter(has_text=title)

    def expect_card(self, title, visible=True):
        if visible:
            expect(self.card(title)).to_be_visible()
        else:
            expect(self.card(title)).to_have_count(0)

    def filter(self, label):
        with self.page.expect_response(
                lambda r: "/notice/list" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name=label, exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"通知列表加载失败: {body}"
        return body

    def mark_read(self, title):
        card = self.card(title)
        with self.page.expect_response(
                lambda r: "/notice/" in r.url and r.url.endswith("/read"),
                timeout=10000) as resp:
            card.get_by_role("button", name="标记已读").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"标记已读失败: {body}"
        expect(self.card(title).get_by_role("button", name="标记已读")).to_have_count(0)
        return body

    def go_exception(self, title):
        self.card(title).get_by_role("button", name="查看异常单").click()
        self.page.wait_for_url("**/exception.html?exceptionId=*", timeout=10000)

    def expect_viewing_exception(self, exception_id):
        expect(self.page).to_have_url(re.compile(rf"exceptionId={exception_id}(?:\D|$)"))
