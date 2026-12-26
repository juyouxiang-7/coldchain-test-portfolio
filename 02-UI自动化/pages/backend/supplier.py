from .base import BackendPage
import re
from playwright.sync_api import expect


class SupplierPage(BackendPage):
    PATH = "/supplier.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name=re.compile("新增供应商"))).to_be_visible()
        expect(self.page.locator("tbody tr").first).to_be_visible()
        return self

    def row(self, name):
        return self.page.locator("tbody tr").filter(has_text=name)

    def create(self, name, contact="PW联系人", phone="+66-81-0000000",
               address="泰国尖竹汶府", scope="金枕头榴莲"):
        self.page.get_by_role("button", name=re.compile("新增供应商")).click()
        modal = self.page.locator(".modal-overlay")
        expect(modal).to_be_visible()
        modal.get_by_placeholder("如：泰国尖竹汶榴莲合作社").fill(name)
        modal.get_by_placeholder("如：Somchai").fill(contact)
        modal.get_by_placeholder("如：+66-81-2345678").fill(phone)
        modal.get_by_placeholder("如：泰国尖竹汶府").fill(address)
        modal.get_by_placeholder("如：金枕头榴莲、干尧榴莲").fill(scope)
        with self.page.expect_response(
                lambda r: "/supplier/add" in r.url, timeout=10000) as resp:
            modal.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"新增供应商失败: {body}"
        expect(modal).to_be_hidden()

    def delete(self, name):
        self.row(name).get_by_title("删除").click()
        confirm = self.page.locator(".modal-overlay").filter(has_text="确认删除")
        expect(confirm).to_be_visible()
        with self.page.expect_response(
                lambda r: "/supplier/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            confirm.get_by_role("button", name="确认删除", exact=True).click()
        return resp.value.json()

    def try_delete_blocked(self, name):
        self.toast_gone()
        body = self.delete(name)
        assert body.get("code") != 200, f"被引用供应商不应删除成功: {body}"
        expect(self.toast).to_contain_text("无法删除")
        return body


class RecyclePage(BackendPage):
    PATH = "/recycle.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="商品", exact=True)).to_be_visible()
        return self

    def switch_tab(self, label, type_key):
        with self.page.expect_response(
                lambda r: "/recycle/list" in r.url and f"type={type_key}" in r.url,
                timeout=10000) as resp:
            self.page.get_by_role("button", name=label, exact=True).click()
        assert resp.value.json().get("code") == 200

    def expect_scope_note(self):
        """RQ-05：页面说明条明示能力边界——只支持恢复，物理清除走运维清理脚本"""
        note = self.page.get_by_text("回收站支持").first
        expect(note).to_be_visible()
        expect(note).to_contain_text("物理清除")
        expect(note).to_contain_text("运维")
        return self

    def row(self, name):
        return self.page.locator("tbody tr").filter(has_text=name)

    def restore(self, name):
        row = self.row(name)
        expect(row).to_be_visible()
        # 恢复走原生 confirm() + 成功后 alert()，两次对话框都要接受，否则会一直挂起
        self.page.on("dialog", lambda d: d.accept())
        with self.page.expect_response(
                lambda r: "/restore" in r.url and r.request.method == "POST",
                timeout=10000) as resp:
            row.get_by_role("button", name="恢复", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"恢复失败: {body}"
        expect(row).to_have_count(0)
