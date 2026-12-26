from .base import BackendPage
from datetime import datetime
from datetime import timedelta
from playwright.sync_api import expect


class TaskPage(BackendPage):
    PATH = "/task.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="新建任务")).to_be_visible()
        return self

    def _select(self, label):
        return self.page.locator(f"label:has-text('{label}') + select")

    def create_task(self, remark):
        self.page.get_by_role("button", name="新建任务").click()
        expect(self.page.locator("textarea[placeholder='填写任务备注信息']")).to_be_visible()
        for label in ("运输路线", "运输车辆", "境外司机", "货物类型"):
            sel = self._select(label)
            expect(sel.locator("option").nth(1)).to_be_attached()
            sel.select_option(index=1)
        self.page.locator("label:has-text('要求温度') + input").fill("-18")
        self.page.locator("label:has-text('计划开始时间') + input").fill(
            (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"))
        self.page.locator("label:has-text('计划结束时间') + input").fill(
            (datetime.now() + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"))
        self.page.locator("textarea[placeholder='填写任务备注信息']").fill(remark)
        self.page.get_by_role("button", name="保存", exact=True).click()
        self.expect_toast("添加成功")

    def search(self, keyword):
        self.page.get_by_placeholder("搜索任务编号、司机或路线...").fill(keyword)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def row(self, task_no):
        return self.page.locator("tbody tr").filter(
            has=self.page.locator(f"strong:text-is('{task_no}')"))

    def delete_task(self, task_no):
        self.toast_gone()
        self.row(task_no).get_by_title("删除").click()
        self.page.locator("#confirmDelete").click()
        expect(self.row(task_no)).to_have_count(0)

    def expect_data_row_count(self, n):
        expect(self.page.locator("tbody tr:has(td strong)")).to_have_count(n)

    def try_change_status(self, task_no, status_label):
        """打开编辑弹窗改任务状态并保存（不假设成功；失败分支弹窗不关闭）"""
        self.row(task_no).get_by_title("编辑").click()
        modal = self.page.locator(".modal-overlay")
        expect(modal).to_be_visible()
        modal.locator("label:has-text('任务状态') + select").select_option(label=status_label)
        modal.get_by_role("button", name="保存", exact=True).click()
        return modal

    def cancel_modal(self):
        modal = self.page.locator(".modal-overlay")
        modal.get_by_role("button", name="取消", exact=True).click()
        expect(modal).to_be_hidden()
