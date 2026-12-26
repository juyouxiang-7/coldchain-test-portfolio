from .base import BackendPage
from playwright.sync_api import expect


class ExceptionPage(BackendPage):
    PATH = "/exception.html"

    def open(self):
        super().open()
        expect(self.page.locator("#exceptionBody")).to_be_visible()
        return self

    def row(self, exc_id):
        return self.page.locator("#exceptionBody tr").filter(
            has=self.page.locator(f"td:nth-child(1):text-is('{exc_id}')"))

    def expect_badge(self, exc_id, text):
        expect(self.row(exc_id).locator(".badge")).to_have_text(text)

    def process(self, exc_id, status_label, result_text):
        row = self.row(exc_id)
        expect(row).to_be_visible()
        row.get_by_role("button", name="查看 / 处理").click()
        modal = self.page.locator("#processModal")
        expect(modal).to_be_visible()
        modal.locator("#procStatus").select_option(label=status_label)
        modal.locator("#procResult").fill(result_text)
        modal.locator("#procSubmit").click()
        expect(self.page.get_by_text("处理成功，处理人已记录", exact=True)).to_be_visible()
        expect(modal).to_be_hidden()
