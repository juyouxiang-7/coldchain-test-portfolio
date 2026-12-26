from .base import BackendPage
from playwright.sync_api import expect


class NodePage(BackendPage):
    PATH = "/node.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="新增节点")).to_be_visible()
        expect(self.page.locator("#nodeTableBody tr").first).to_be_visible()
        return self

    def row(self, name):
        return self.page.locator("#nodeTableBody tr").filter(has_text=name)

    def expect_row_visible(self, name):
        expect(self.row(name)).to_be_visible()

    def expect_row_absent(self, name):
        expect(self.row(name)).to_have_count(0)

    @property
    def toast(self):
        return self.page.locator("div[style*='border-left']").last

    def expect_toast(self, text):
        expect(self.toast).to_contain_text(text)

    def search(self, keyword):
        self.page.locator("#searchKey").fill(keyword)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def filter_type(self, type_value):
        self.page.locator("#filterStatus").select_option(type_value)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def reset(self):
        self.page.get_by_role("button", name="重置", exact=True).click()

    def _modal(self):
        return self.page.locator("#nodeModal")

    def open_add(self):
        self.page.get_by_role("button", name="新增节点").click()
        expect(self._modal()).to_be_visible()
        return self

    def fill_form(self, code, name, node_type="warehouse", location="PW测试位置",
                  contact="PW联系人", phone="13800000009", sort_order=7, remark="PW冒烟"):
        modal = self._modal()
        modal.locator("#modalNodeCode").fill(code)
        modal.locator("#modalNodeName").fill(name)
        modal.locator("#modalNodeType").select_option(node_type)
        modal.locator("#modalLocation").fill(location)
        modal.locator("#modalContactPerson").fill(contact)
        modal.locator("#modalContactPhone").fill(phone)
        modal.locator("#modalSortOrder").fill(str(sort_order))
        modal.locator("#modalRemark").fill(remark)

    def _submit_add(self):
        with self.page.expect_response(
                lambda r: "/logisticsNode/add" in r.url, timeout=10000) as resp:
            self._modal().locator("#modalSubmitBtn").click()
        return resp.value.json()

    def add(self, code, name, **form):
        self.open_add()
        self.fill_form(code, name, **form)
        body = self._submit_add()
        assert body.get("code") == 200, f"新增节点失败: {body}"
        expect(self._modal()).to_be_hidden()
        self.expect_toast("添加成功")
        self.expect_row_visible(name)
        return body

    def try_add_expect_reject(self, code, name, **form):
        self.open_add()
        self.fill_form(code, name, **form)
        body = self._submit_add()
        expect(self._modal()).to_be_visible()
        return body

    def close_modal(self):
        self._modal().get_by_role("button", name="取消", exact=True).click()
        expect(self._modal()).to_be_hidden()

    def edit(self, name, new_name=None, new_location=None):
        self.row(name).get_by_title("编辑").click()
        modal = self._modal()
        expect(modal).to_be_visible()
        expect(modal.locator("#modalTitle")).to_have_text("编辑节点")
        if new_name:
            modal.locator("#modalNodeName").fill(new_name)
        if new_location:
            modal.locator("#modalLocation").fill(new_location)
        with self.page.expect_response(
                lambda r: "/logisticsNode/update" in r.url, timeout=10000) as resp:
            modal.locator("#modalSubmitBtn").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"修改节点失败: {body}"
        expect(modal).to_be_hidden()
        self.expect_toast("修改成功")
        return body

    def delete(self, name, expect_ok=True):
        self.row(name).get_by_title("删除").click()
        ok = self.page.locator("#ndOk")
        expect(ok).to_be_visible()
        with self.page.expect_response(
                lambda r: "/logisticsNode/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            ok.click()
        body = resp.value.json()
        if expect_ok:
            assert body.get("code") == 200, f"删除节点失败: {body}"
            self.expect_toast("删除成功")
            self.expect_row_absent(name)
        return body
