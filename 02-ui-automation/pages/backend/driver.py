from .base import BackendPage
from playwright.sync_api import expect


class DriverPage(BackendPage):
    PATH = "/driver.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="新增司机")).to_be_visible()
        expect(self.page.locator("#driverTableBody tr").first).to_be_visible()
        return self

    def row(self, name):
        return self.page.locator("#driverTableBody tr").filter(has_text=name)

    def expect_row_visible(self, name):
        expect(self.row(name)).to_be_visible()

    def expect_row_absent(self, name):
        expect(self.row(name)).to_have_count(0)

    @property
    def toast(self):
        return self.page.locator("div[style*='border-left']").last

    def expect_toast(self, text):
        expect(self.toast).to_contain_text(text)

    def _query(self):
        with self.page.expect_response(
                lambda r: "/driver/list" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="查询", exact=True).click()
        return resp.value.json()

    def search(self, keyword=None, status=None, license_type=None):
        if keyword is not None:
            self.page.locator("#searchKeyword").fill(keyword)
        if status is not None:
            self.page.locator("#filterStatus").select_option(status)
        if license_type is not None:
            self.page.locator("#filterLicense").select_option(license_type)
        return self._query()

    def reset(self):
        with self.page.expect_response(
                lambda r: "/driver/list" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="重置", exact=True).click()
        return resp.value.json()

    def _modal(self):
        return self.page.locator("#driverModal")

    def open_add(self):
        self.page.get_by_role("button", name="新增司机").click()
        expect(self._modal()).to_be_visible()
        return self

    def fill_form(self, name, phone, license_no, license_type="B2",
                  age="36", years="11", status_label="在职"):
        modal = self._modal()
        modal.locator("#modalDriverName").fill(name)
        modal.locator("#modalLicenseNo").fill(license_no)
        modal.locator("#modalLicenseType").select_option(license_type)
        modal.locator("#modalPhone").fill(phone)
        modal.locator("#modalAge").fill(str(age))
        modal.locator("#modalDrivingYears").fill(str(years))
        modal.locator("#modalStatus").select_option(label=status_label)

    def _submit_add(self):
        with self.page.expect_response(
                lambda r: "/driver/add" in r.url, timeout=10000) as resp:
            self._modal().locator("#modalSubmitBtn").click()
        return resp.value.json()

    def add(self, name, phone, license_no, **form):
        self.open_add()
        self.fill_form(name, phone, license_no, **form)
        body = self._submit_add()
        assert body.get("code") == 200, f"新增司机失败: {body}"
        expect(self._modal()).to_be_hidden()
        self.expect_toast("添加成功")
        self.expect_row_visible(name)
        return body

    def try_add_expect_reject(self, name, phone, license_no, **form):
        self.open_add()
        self.fill_form(name, phone, license_no, **form)
        body = self._submit_add()
        expect(self._modal()).to_be_visible()
        return body

    def try_add_invalid_phone(self, name, phone, license_no):
        """手机号格式前端拦截：不发请求，仅 toast，弹窗不关闭"""
        self.open_add()
        self.fill_form(name, phone, license_no)
        self._modal().locator("#modalSubmitBtn").click()
        self.expect_toast("请输入正确的手机号码")

    def close_modal(self):
        self._modal().get_by_role("button", name="取消", exact=True).click()
        expect(self._modal()).to_be_hidden()

    def license_info(self, name, license_no):
        self.row(name).locator("button[onclick^='showLicense']").click()
        overlay = self.page.locator(
            "xpath=//div[(contains(@style,'z-index:2000') or contains(@style,'z-index: 2000')) "
            "and not(contains(@class,'toast'))]")
        expect(overlay).to_contain_text(f"驾驶证信息 — {name}")
        expect(overlay).to_contain_text(license_no)
        overlay.get_by_role("button", name="关闭", exact=True).click()
        expect(overlay).to_be_hidden()

    def edit(self, name, new_name=None, status_label=None):
        self.row(name).locator("button[onclick^='editDriver']").click()
        modal = self._modal()
        expect(modal).to_be_visible()
        expect(modal.locator("#modalTitle")).to_have_text("编辑司机")
        if new_name:
            modal.locator("#modalDriverName").fill(new_name)
        if status_label:
            modal.locator("#modalStatus").select_option(label=status_label)
        with self.page.expect_response(
                lambda r: "/driver/update" in r.url, timeout=10000) as resp:
            modal.locator("#modalSubmitBtn").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"修改司机失败: {body}"
        expect(modal).to_be_hidden()
        return body

    def open_edit_modal(self, name):
        self.row(name).locator("button[onclick^='editDriver']").click()
        modal = self._modal()
        expect(modal).to_be_visible()
        return modal

    def edit_vehicle_options(self, name):
        """编辑弹窗「绑定车辆」全部 option：[{value,text,disabled}]（首项为未分配）"""
        modal = self.open_edit_modal(name)
        sel = modal.locator("#modalVehiclePlate")
        expect(sel.locator("option").nth(1)).to_be_attached(timeout=10000)
        opts = []
        for i in range(sel.locator("option").count()):
            o = sel.locator("option").nth(i)
            opts.append({"value": o.get_attribute("value") or "",
                         "text": o.inner_text().strip(), "disabled": o.is_disabled()})
        return modal, opts

    def edit_bind_vehicle(self, name, plate):
        modal = self.open_edit_modal(name)
        sel = modal.locator("#modalVehiclePlate")
        expect(sel.locator(f"option[value='{plate}']")).to_be_attached(timeout=10000)
        sel.select_option(plate)
        with self.page.expect_response(
                lambda r: "/driver/update" in r.url, timeout=10000) as resp:
            modal.locator("#modalSubmitBtn").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"司机页绑定车辆失败: {body}"
        expect(modal).to_be_hidden()
        expect(self.row(name)).to_contain_text(plate)
        return body

    def delete(self, name, expect_ok=True):
        self.row(name).locator("button[onclick^='deleteDriver']").click()
        btn = self.page.locator("#confirmDelete")
        expect(btn).to_be_visible()
        with self.page.expect_response(
                lambda r: "/driver/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            btn.click()
        body = resp.value.json()
        if expect_ok:
            assert body.get("code") == 200, f"删除司机失败: {body}"
            self.expect_row_absent(name)
        return body
