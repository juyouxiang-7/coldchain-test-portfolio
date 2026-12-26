from .base import BackendPage
import json
import re
from playwright.sync_api import expect


class TracePage(BackendPage):
    PATH = "/trace.html"

    def open(self):
        super().open()
        expect(self.page.locator("select.form-select").first).to_be_visible()
        return self

    def select_task(self, task_no):
        sel = self.page.locator("select.form-select").first
        expect(sel.locator(f"option[value='{task_no}']")).to_be_attached(timeout=10000)
        with self.page.expect_response(
                lambda r: "/trace/query" in r.url, timeout=10000) as resp:
            sel.select_option(task_no)
        body = resp.value.json()
        assert body.get("code") == 200, f"溯源查询失败: {body}"
        return body["data"]

    def filter_by_node_type(self, node_type):
        self.page.locator("select.form-select").nth(1).select_option(node_type)
        with self.page.expect_response(
                lambda r: "/trace/query" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name=re.compile(r"^查询")).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"溯源筛选查询失败: {body}"
        return body["data"]

    def timeline(self):
        return self.page.locator(".timeline-item")

    def titles(self):
        return [t.strip() for t in self.page.locator(".timeline-title").all_inner_texts()]

    def expect_success_dot(self):
        expect(self.page.locator(".timeline-dot.success").first).to_be_visible()

    def expect_empty(self, text="暂无流转轨迹"):
        expect(self.page.locator(".empty-state-title")).to_contain_text(text)

    def export_report(self):
        """点击「导出报告」捕获下载 JSON，返回 (suggested_filename, parsed_body)"""
        with self.page.expect_download(timeout=15000) as dl:
            self.page.get_by_role("button", name=re.compile("导出报告")).click()
        download = dl.value
        path = download.path()
        with open(path, encoding="utf-8") as f:
            body = json.load(f)
        return download.suggested_filename, body
