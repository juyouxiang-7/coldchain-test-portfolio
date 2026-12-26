from .base import BackendPage
from playwright.sync_api import expect


class CustomsPage(BackendPage):
    PATH = "/customs.html"

    def open(self):
        super().open()
        expect(self.page.get_by_placeholder("搜索订单号或报关单号...")).to_be_visible()
        return self

    def _select(self, label):
        return self.page.locator(f"label:has-text('{label}') + select")

    def row_by_order(self, order_no):
        return self.page.locator("tbody tr").filter(
            has=self.page.locator(f"td:nth-child(2):text-is('{order_no}')"))

    def row_by_decl(self, decl_no):
        return self.page.locator("tbody tr").filter(
            has=self.page.locator(f"td:nth-child(3):text-is('{decl_no}')"))

    def declaration_no(self, row):
        return row.locator("td").nth(2).inner_text().strip()

    def create(self, order_no, remark=""):
        self.page.get_by_role("button", name="新增通关").click()
        order_sel = self._select("订单号")
        expect(order_sel.locator(f"option[value='{order_no}']")).to_be_attached()
        order_sel.select_option(order_no)
        cargo = self._select("货物名称")
        expect(cargo.locator("option").nth(1)).to_be_attached()
        cargo.select_option(index=1)
        self.page.locator("label:has-text('原产国') + input").fill("泰国")
        self.page.locator("label:has-text('口岸') + input").fill("磨憨口岸")
        self.page.locator("textarea[placeholder='请输入备注信息']").fill(remark)
        self.page.get_by_role("button", name="保存", exact=True).click()
        self.expect_toast("添加成功")
        return order_no

    def search(self, keyword):
        self.page.get_by_placeholder("搜索订单号或报关单号...").fill(keyword)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def filter_status(self, label, keyword=None):
        if keyword is not None:
            self.page.get_by_placeholder("搜索订单号或报关单号...").fill(keyword)
        self.page.locator(".filter-bar select").first.select_option(label=label)
        with self.page.expect_response(
                lambda r: "/customs/list" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="查询", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"报关列表查询失败: {body}"
        return body

    def expect_all_status_badges(self, decl_no, label):
        expect(self.row_by_decl(decl_no)).to_be_visible()
        badges = self.page.locator("tbody tr td:nth-child(6) .badge")
        texts = [t.strip() for t in badges.all_inner_texts()]
        assert texts and all(t == label for t in texts), \
            f"筛选「{label}」出现混态或空结果: {texts}"

    def edit_status(self, decl_no, page_label="报关中"):
        self.row_by_decl(decl_no).get_by_title("编辑").click()
        sel = self._select("通关状态")
        expect(sel).to_be_visible()
        sel.select_option(label=page_label)
        self.page.get_by_role("button", name="保存", exact=True).click()
        self.expect_toast("修改成功")

    def try_edit_status(self, decl_no, page_label):
        """提交一次状态变更但不假设成功：失败分支弹窗不自动关闭，需调用方断言后 cancel_edit"""
        self.row_by_decl(decl_no).get_by_title("编辑").click()
        sel = self._select("通关状态")
        expect(sel).to_be_visible()
        sel.select_option(label=page_label)
        self.page.get_by_role("button", name="保存", exact=True).click()

    def cancel_edit(self):
        modal = self.page.locator(".modal-overlay")
        modal.get_by_role("button", name="取消", exact=True).click()
        expect(modal).to_be_hidden()

    def delete_row(self, row):
        self.toast_gone()
        row.get_by_title("删除").click()
        self.page.get_by_role("button", name="确认删除", exact=True).click()

    def expect_status(self, decl_no, text):
        expect(self.row_by_decl(decl_no).locator("td").nth(5)).to_have_text(text)
