from .base import BackendPage
import base64
import re
from pathlib import Path
from playwright.sync_api import expect


class ImportPage(BackendPage):
    PATH = "/import.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name=re.compile("下载模板"))).to_be_visible()
        return self

    def choose_type(self, label):
        self.page.get_by_role("button", name=label, exact=True).click()

    def download_template(self):
        with self.page.expect_download(timeout=10000) as dl:
            self.page.get_by_role("button", name=re.compile("下载模板")).click()
        return dl.value.suggested_filename

    def write_xlsx(self, rows, path):
        """用页面自带的 SheetJS 生成 xlsx（列名即模板表头）"""
        b64 = self.page.evaluate(
            "rows => { const ws = XLSX.utils.json_to_sheet(rows);"
            " const wb = XLSX.utils.book_new();"
            " XLSX.utils.book_append_sheet(wb, ws, 'data');"
            " return XLSX.write(wb, {type: 'base64', bookType: 'xlsx'}); }", rows)
        Path(path).write_bytes(base64.b64decode(b64))
        return path

    def upload(self, xlsx_path):
        self.page.locator("input[type='file']").set_input_files(str(xlsx_path))
        expect(self.page.get_by_role(
            "button", name=re.compile(r"开始导入（\d+ 行）"))).to_be_visible()

    def upload_expect_preview(self, xlsx_path):
        """按设计稿：解析完成后应显示「已解析 N 行，字段预览：…」且无成功横幅"""
        self.page.locator("input[type='file']").set_input_files(str(xlsx_path))
        expect(self.page.get_by_text(re.compile(r"已解析 \d+ 行")).first).to_be_visible()

    def submit(self):
        btn = self.page.get_by_role("button", name=re.compile("开始导入"))
        expect(btn).to_be_enabled()
        with self.page.expect_response(
                lambda r: "/import/" in r.url, timeout=10000) as resp:
            btn.click()
        return resp.value.json()

    def expect_success(self, text):
        expect(self.page.get_by_text(text).first).to_be_visible()

    def expect_error(self, *fragments):
        for f in fragments:
            expect(self.page.get_by_text(f).first).to_be_visible()

    def body_text(self):
        return self.page.locator("main").inner_text()
