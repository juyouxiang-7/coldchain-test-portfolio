import re

from playwright.sync_api import expect


class BackendPage:
    PATH = "/"

    def __init__(self, page):
        self.page = page

    def open(self):
        self.page.goto(self.PATH)
        return self

    def expect_url_contains(self, fragment):
        expect(self.page).to_have_url(re.compile(re.escape(fragment)))

    @property
    def toast(self):
        return self.page.locator(".toast")

    def expect_toast(self, text):
        expect(self.toast).to_contain_text(text)

    def toast_gone(self):
        try:
            self.toast.wait_for(state="hidden", timeout=6000)
        except Exception:
            pass
