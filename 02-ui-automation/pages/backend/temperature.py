from .base import BackendPage
import re
from playwright.sync_api import expect


class TemperaturePage(BackendPage):
    PATH = "/temperature.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name=re.compile("录入温湿度"))).to_be_visible()
        return self

    def add_record(self, task_id, temp, humidity, remark="", node_index=1):
        self.page.get_by_role("button", name=re.compile("录入温湿度")).click()
        modal = self.page.locator("#addModal")
        expect(modal).to_be_visible()
        task_sel = self.page.locator("#addTaskSelect")
        expect(task_sel.locator(f"option[value='{task_id}']")).to_be_attached()
        task_sel.select_option(str(task_id))
        expect(self.page.locator("#addVehiclePlate")).not_to_have_value("")
        node = self.page.locator("#addNode")
        expect(node.locator("option").nth(node_index)).to_be_attached()
        node.select_option(index=node_index)
        self.page.locator("#addCurrentTemp").fill(str(temp))
        self.page.locator("#addCurrentHumidity").fill(str(humidity))
        if remark:
            self.page.locator("#addRemark").fill(remark)
        self.page.get_by_role("button", name="确认录入", exact=True).click()
        expect(self.page.get_by_text("温湿度记录录入成功", exact=True)).to_be_visible()
        expect(modal).to_be_hidden()

    def expect_has_abnormal(self):
        expect(self.page.locator(".cell-abnormal").first).to_be_visible()

    def cell(self, task_no, temp, cell_cls="cell-"):
        return self.page.locator(
            f"xpath=//div[contains(@class,'task-section-header')][contains(.,'{task_no}')]"
            f"/following-sibling::div[contains(@class,'matrix-container')]"
            f"//td[contains(@class,'{cell_cls}')][contains(.,'{temp:.1f}°C')]")

    def expect_cell(self, task_no, temp, cell_cls):
        self.filter_task(task_no)
        expect(self.cell(task_no, temp, cell_cls).first).to_be_visible()

    def expect_no_cell(self, task_no, temp, cell_cls):
        self.filter_task(task_no)
        expect(self.cell(task_no, temp, cell_cls)).to_have_count(0)

    def open_detail(self, task_no, temp):
        self.filter_task(task_no)
        c = self.cell(task_no, temp).first
        expect(c).to_be_visible()
        c.click()
        overlay = self.page.locator(".detail-modal-overlay").filter(has_text="温湿度详情").last
        expect(overlay).to_be_visible()
        return overlay

    def edit_detail_temp(self, task_no, old_temp, new_temp):
        overlay = self.open_detail(task_no, old_temp)
        overlay.locator("#editCurrentTemp").fill(str(new_temp))
        overlay.get_by_role("button", name=re.compile("保存修改")).click()
        expect(self.page.get_by_text("修改成功", exact=True)).to_be_visible()
        expect(overlay).to_be_hidden()

    def delete_record(self, task_no, temp):
        overlay = self.open_detail(task_no, temp)
        overlay.get_by_role("button", name=re.compile("删除")).click()
        self.page.locator("#confirmModal").get_by_role("button", name="确认执行").click()
        expect(self.page.get_by_text("删除成功", exact=True)).to_be_visible()

    def expect_remedy_category(self, category):
        expect(self.page.locator("#abnormalModal").get_by_text(category, exact=False).first).to_be_visible()

    def filter_task(self, task_no):
        self.page.locator("#filterTaskNo").fill(task_no)
        return self

    def stats(self):
        return (int(self.page.locator("#statNormal").inner_text()),
                int(self.page.locator("#statAbnormal").inner_text()))

    def expect_stats(self, normal, abnormal):
        expect(self.page.locator("#statNormal")).to_have_text(str(normal))
        expect(self.page.locator("#statAbnormal")).to_have_text(str(abnormal))

    def set_range(self, value):
        self.page.locator("#statRange").select_option(str(value))
        return self

    def open_abnormal_analysis(self):
        self.page.locator(".stat-card.clickable").click()
        expect(self.page.locator("#abnormalModal")).to_be_visible()
        return self

    def mini_stats(self):
        cards = self.page.locator("#abnormalContent .mini-stat-card")
        expect(cards).to_have_count(3)
        return tuple(int(cards.nth(i).locator(".mini-stat-value").inner_text())
                     for i in range(3))

    def close_abnormal_analysis(self):
        self.page.locator("#abnormalModal").get_by_role("button", name="关闭", exact=True).click()
        expect(self.page.locator("#abnormalModal")).to_be_hidden()
        return self
