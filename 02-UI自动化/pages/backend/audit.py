from .base import BackendPage
from playwright.sync_api import expect


class AuditPage(BackendPage):
    PATH = "/audit.html"

    def open(self):
        super().open()
        expect(self.page.locator("#auditBody tr").first).to_be_visible()
        return self

    def open_expect_denied(self):
        self.page.goto(self.PATH)
        expect(self.page.get_by_text("无权限访问", exact=True)).to_be_visible()
        return self

    def filter(self, operator="", endpoint="", start=None, end=None):
        self.page.locator("#fOperator").fill(operator)
        self.page.locator("#fEndpoint").fill(endpoint)
        if start is not None:
            self.page.locator("#fStart").fill(start)
        if end is not None:
            self.page.locator("#fEnd").fill(end)
        with self.page.expect_response(
                lambda r: "/audit/page" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="查询", exact=True).click()
        return resp.value.json()

    def expect_empty_state(self):
        expect(self.page.locator("#auditBody")).to_contain_text("暂无审计记录")
        expect(self.page.locator(".topbar-title")).to_have_text("操作审计日志")

    def rows(self):
        return self.page.locator("#auditBody tr")

    def expect_rows(self, n):
        expect(self.rows()).to_have_count(n)

    def row_texts(self):
        return [t.strip() for t in self.rows().all_inner_texts()]

    def expect_info(self, *fragments):
        info = self.page.locator("#auditPageInfo")
        for f in fragments:
            expect(info).to_contain_text(f)

    def expect_prev_disabled(self):
        expect(self.page.locator("#auditPrev")).to_be_disabled()

    def expect_prev_enabled(self):
        expect(self.page.locator("#auditPrev")).to_be_enabled()

    def expect_next_disabled(self):
        expect(self.page.locator("#auditNext")).to_be_disabled()

    def expect_next_enabled(self):
        expect(self.page.locator("#auditNext")).to_be_enabled()

    def click_next(self):
        with self.page.expect_response(
                lambda r: "/audit/page" in r.url, timeout=10000) as resp:
            self.page.locator("#auditNext").click()
        return resp.value.json()

    def click_prev(self):
        with self.page.expect_response(
                lambda r: "/audit/page" in r.url, timeout=10000) as resp:
            self.page.locator("#auditPrev").click()
        return resp.value.json()

    def change_page_size(self, size):
        with self.page.expect_response(
                lambda r: "/audit/page" in r.url, timeout=10000) as resp:
            self.page.locator("#auditPageSize").select_option(str(size))
        return resp.value.json()
