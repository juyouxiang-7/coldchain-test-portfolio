from .base import BackendPage
from playwright.sync_api import expect


class VehiclePage(BackendPage):
    PATH = "/vehicle.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="新增车辆")).to_be_visible()
        expect(self.page.locator("#vehicleTableBody tr").first).to_be_visible()
        return self

    def row(self, plate):
        return self.page.locator("#vehicleTableBody tr").filter(has_text=plate)

    def expect_row_visible(self, plate):
        expect(self.row(plate)).to_be_visible()

    def expect_row_absent(self, plate):
        expect(self.row(plate)).to_have_count(0)

    def expect_row_contains(self, plate, text):
        expect(self.row(plate)).to_contain_text(text)

    @property
    def toast(self):
        return self.page.locator("div[style*='border-left']").last

    def expect_toast(self, text):
        expect(self.toast).to_contain_text(text)

    def search(self, keyword):
        self.page.locator("#searchKey").fill(keyword)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def filter_status(self, label):
        self.page.locator("#filterStatus").select_option(label=label)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def reset(self):
        self.page.get_by_role("button", name="重置", exact=True).click()

    def _modal(self):
        return self.page.locator("#vehicleModal")

    def open_add(self):
        self.page.get_by_role("button", name="新增车辆").click()
        expect(self._modal()).to_be_visible()
        return self

    def fill_form(self, plate, vtype="冷藏车", max_load="8.5",
                  temp_min="-20", temp_max="5", status_label="闲置"):
        modal = self._modal()
        modal.locator("#modalPlateNo").fill(plate)
        modal.locator("#modalVehicleType").fill(vtype)
        modal.locator("#modalMaxLoad").fill(str(max_load))
        modal.locator("#modalTempMin").fill(str(temp_min))
        modal.locator("#modalTempMax").fill(str(temp_max))
        modal.locator("#modalVehicleStatus").select_option(label=status_label)

    def _submit_add(self):
        with self.page.expect_response(
                lambda r: "/vehicle/add" in r.url, timeout=10000) as resp:
            self._modal().locator("#modalSubmitBtn").click()
        return resp.value.json()

    def add(self, plate, **form):
        self.open_add()
        self.fill_form(plate, **form)
        body = self._submit_add()
        assert body.get("code") == 200, f"新增车辆失败: {body}"
        expect(self._modal()).to_be_hidden()
        self.expect_toast("添加成功")
        self.expect_row_visible(plate)
        return body

    def try_add_expect_reject(self, plate, **form):
        self.open_add()
        self.fill_form(plate, **form)
        body = self._submit_add()
        expect(self._modal()).to_be_visible()
        return body

    def close_modal(self):
        self._modal().get_by_role("button", name="取消", exact=True).click()
        expect(self._modal()).to_be_hidden()

    def edit(self, plate, new_type=None, status_label=None):
        self.row(plate).locator("button[onclick^='editVehicle']").click()
        modal = self._modal()
        expect(modal).to_be_visible()
        expect(modal.locator("#modalTitle")).to_have_text("编辑车辆")
        if new_type:
            modal.locator("#modalVehicleType").fill(new_type)
        if status_label:
            modal.locator("#modalVehicleStatus").select_option(label=status_label)
        with self.page.expect_response(
                lambda r: "/vehicle/update" in r.url, timeout=10000) as resp:
            modal.locator("#modalSubmitBtn").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"修改车辆失败: {body}"
        expect(modal).to_be_hidden()
        return body

    def _bind_modal(self, plate):
        self.row(plate).locator("button[onclick^='bindDriver']").click()
        sel = self.page.locator("#bindDriverSelect")
        expect(sel).to_be_visible()
        return sel

    def bind_panel(self, plate):
        sel = self._bind_modal(plate)
        panel = sel.locator("xpath=ancestor::div[contains(@style,'position') and contains(@style,'fixed')][1]")
        expect(panel).to_contain_text(f"绑定司机 — {plate}")
        return panel

    def bind_options(self, plate):
        """打开绑定弹窗并读取候选司机：返回 (panel, select, [option文本])（首项为不绑定）"""
        sel = self._bind_modal(plate)
        panel = sel.locator("xpath=ancestor::div[contains(@style,'position') and contains(@style,'fixed')][1]")
        expect(sel.locator("option").nth(1)).to_be_attached(timeout=10000)
        opts = [sel.locator("option").nth(i).inner_text().strip()
                for i in range(sel.locator("option").count())]
        return panel, sel, opts

    def close_bind_panel(self, panel):
        panel.get_by_role("button", name="取消", exact=True).click()
        expect(self.page.locator("#bindDriverSelect")).to_be_hidden()

    def bind_driver(self, plate, driver_id):
        sel = self._bind_modal(plate)
        expect(sel.locator(f"option[value='{driver_id}']")).to_be_attached()
        sel.select_option(str(driver_id))
        with self.page.expect_response(
                lambda r: "/vehicle/update" in r.url, timeout=10000) as resp:
            self.page.locator("#bindDriverOk").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"绑定司机失败: {body}"
        expect(self.page.locator("#bindDriverSelect")).to_be_hidden()
        return body

    def unbind_driver(self, plate):
        sel = self._bind_modal(plate)
        sel.select_option("")
        with self.page.expect_response(
                lambda r: "/vehicle/update" in r.url, timeout=10000) as resp:
            self.page.locator("#bindDriverOk").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"解绑司机失败: {body}"
        expect(self.page.locator("#bindDriverSelect")).to_be_hidden()
        return body

    def delete(self, plate, expect_ok=True):
        self.row(plate).locator("button[onclick^='deleteVehicle']").click()
        btn = self.page.locator("#confirmDelete")
        expect(btn).to_be_visible()
        with self.page.expect_response(
                lambda r: "/vehicle/delete/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            btn.click()
        body = resp.value.json()
        if expect_ok:
            assert body.get("code") == 200, f"删除车辆失败: {body}"
            self.expect_row_absent(plate)
        return body
