from .base import BackendPage
from playwright.sync_api import expect


class WarehousePage(BackendPage):
    PATH = "/warehouse.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="新增仓库")).to_be_visible()
        expect(self.page.locator(".card").first).to_be_visible()
        return self

    def card(self, name):
        return self.page.locator(".card").filter(has_text=name)

    def expect_card_visible(self, name):
        expect(self.card(name)).to_be_visible()

    def expect_card_absent(self, name):
        expect(self.card(name)).to_have_count(0)

    def search(self, keyword):
        self.page.get_by_placeholder("搜索仓库名称或地址...").fill(keyword)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def filter_status(self, label):
        self.page.locator(".filter-bar select").select_option(label=label)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def _name_input(self):
        return self.page.locator("input[placeholder='如：磨憨口岸冷链仓']")

    def open_create(self):
        self.page.get_by_role("button", name="新增仓库").click()
        expect(self._name_input()).to_be_visible()
        return self

    def fill_form(self, name, address="云南省西双版纳州磨憨口岸PW路1号",
                  wtype="口岸仓", min_temp="2.0", max_temp="8.0",
                  manager="PW仓管", phone="13900010001", remark="PW冒烟仓库"):
        self._name_input().fill(name)
        modal = self.page.locator(
            "xpath=//div[contains(@style,'z-index:1000') or contains(@style,'z-index: 1000')]"
            "[not(contains(@class,'toast'))]")
        modal.locator("select").nth(0).select_option(label=wtype)
        modal.locator("select").nth(1).select_option(label="正常")
        self.page.locator("input[placeholder='如：云南省西双版纳州磨憨口岸']").fill(address)
        self.page.locator("input[placeholder='如：陈仓管']").fill(manager)
        self.page.locator("input[placeholder='如：13900010001']").fill(phone)
        self.page.locator("input[placeholder='2.0']").fill(str(min_temp))
        self.page.locator("input[placeholder='10.0']").fill(str(max_temp))
        self.page.locator("textarea[placeholder='可选备注']").fill(remark)

    def save_create(self):
        with self.page.expect_response(
                lambda r: "/warehouse/add" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"新增仓库失败: {body}"
        expect(self._name_input()).to_be_hidden()
        return body

    def create(self, name, **form):
        self.open_create()
        self.fill_form(name, **form)
        return self.save_create()

    def try_create_expect_reject(self, name, **form):
        """重名等业务拒绝：提交后只返回响应体，弹窗/提示是否保留由用例判断"""
        self.open_create()
        self.fill_form(name, **form)
        with self.page.expect_response(
                lambda r: "/warehouse/add" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        self.page.wait_for_timeout(300)
        return body

    def close_modal(self):
        self.page.get_by_role("button", name="取消", exact=True).click()
        expect(self._name_input()).to_be_hidden()

    def close_modal_if_open(self):
        if self._name_input().count() > 0:
            self.close_modal()

    def modal_open(self):
        return self._name_input().count() > 0

    def edit(self, name, new_name=None, new_address=None):
        self.card(name).locator("button").nth(0).click()
        expect(self._name_input()).to_be_visible()
        if new_name:
            self._name_input().fill(new_name)
        if new_address:
            self.page.locator(
                "input[placeholder='如：云南省西双版纳州磨憨口岸']").fill(new_address)
        with self.page.expect_response(
                lambda r: "/warehouse/update" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"修改仓库失败: {body}"
        expect(self._name_input()).to_be_hidden()
        return body

    def delete(self, name, expect_ok=True):
        self.card(name).locator("button").nth(1).click()
        confirm = self.page.locator("#confirmDelete")
        expect(confirm).to_be_visible()
        with self.page.expect_response(
                lambda r: "/warehouse/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            confirm.click()
        body = resp.value.json()
        if expect_ok:
            assert body.get("code") == 200, f"删除仓库失败: {body}"
            self.expect_card_absent(name)
        return body
