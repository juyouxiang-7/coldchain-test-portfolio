from .base import BackendPage
from playwright.sync_api import expect


class RoutePage(BackendPage):
    PATH = "/route.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="新增路线")).to_be_visible()
        expect(self.page.locator("tbody tr").first).to_be_visible()
        return self

    def row(self, name):
        return self.page.locator("tbody tr").filter(has_text=name)

    def expect_row_visible(self, name):
        expect(self.row(name)).to_be_visible()

    def expect_row_absent(self, name):
        expect(self.row(name)).to_have_count(0)

    @property
    def toast(self):
        return self.page.locator(".toast-message").last

    def expect_toast(self, text):
        expect(self.toast).to_contain_text(text)

    def search(self, keyword):
        self.page.get_by_placeholder("搜索路线名称或途经城市...").fill(keyword)
        self.page.get_by_role("button", name="查询", exact=True).click()

    def _modal(self):
        return self.page.locator(".modal")

    def open_create(self):
        self.page.get_by_role("button", name="新增路线").click()
        modal = self._modal()
        expect(modal).to_be_visible()
        return modal

    def fill_form(self, modal, name, start="PW起点", end="PW终点", distance="1200",
                  duration="1800", waypoints="PW途经1,PW途经2", remark="PW冒烟路线",
                  status_label="正常"):
        modal.get_by_placeholder("例如：北京-上海高速专线").fill(name)
        modal.get_by_placeholder("起点城市").fill(start)
        modal.get_by_placeholder("终点城市").fill(end)
        modal.locator("input[placeholder='0']").nth(0).fill(str(distance))
        modal.locator("input[placeholder='0']").nth(1).fill(str(duration))
        modal.get_by_placeholder("多个途经点用逗号分隔").fill(waypoints)
        modal.get_by_placeholder("可选：填写路线备注信息").fill(remark)
        modal.locator("select").select_option(label=status_label)

    def submit_empty_expect_toast(self, text="请填写必填字段"):
        modal = self.open_create()
        modal.get_by_role("button", name="保存", exact=True).click()
        self.expect_toast(text)
        modal.get_by_role("button", name="取消", exact=True).click()
        expect(modal).to_be_hidden()

    def create(self, name, **form):
        modal = self.open_create()
        self.fill_form(modal, name, **form)
        with self.page.expect_response(
                lambda r: "/route/add" in r.url, timeout=10000) as resp:
            modal.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"新增路线失败: {body}"
        expect(modal).to_be_hidden()
        return body

    def try_create_expect_reject(self, name, **form):
        modal = self.open_create()
        self.fill_form(modal, name, **form)
        with self.page.expect_response(
                lambda r: "/route/add" in r.url, timeout=10000) as resp:
            modal.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        expect(modal).to_be_visible()
        return body

    def close_modal(self):
        modal = self._modal()
        modal.get_by_role("button", name="取消", exact=True).click()
        expect(modal).to_be_hidden()

    def edit(self, name, new_name=None, new_distance=None, status_label=None):
        self.row(name).get_by_title("编辑").click()
        modal = self._modal()
        expect(modal).to_be_visible()
        if new_name:
            modal.get_by_placeholder("例如：北京-上海高速专线").fill(new_name)
        if new_distance is not None:
            modal.locator("input[placeholder='0']").nth(0).fill(str(new_distance))
        if status_label:
            modal.locator("select").select_option(label=status_label)
        with self.page.expect_response(
                lambda r: "/route/update" in r.url, timeout=10000) as resp:
            modal.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"修改路线失败: {body}"
        expect(modal).to_be_hidden()
        return body

    def delete(self, name, expect_ok=True):
        self.row(name).get_by_title("删除").click()
        btn = self.page.locator("#confirmDelete")
        expect(btn).to_be_visible()
        with self.page.expect_response(
                lambda r: "/route/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            btn.click()
        body = resp.value.json()
        if expect_ok:
            assert body.get("code") == 200, f"删除路线失败: {body}"
            self.expect_row_absent(name)
        return body

    def show_tasks(self, name):
        self.row(name).locator("a").click()
        # overlay 是运行时 cssText 动态挂载，直接用标题反向找它所在遮罩，避开同 z-index 的 toast
        heading = self.page.get_by_role("heading", name=f"关联任务 — {name}", exact=True)
        expect(heading).to_be_visible()
        overlay = heading.locator(
            "xpath=ancestor::div[contains(@style,'position: fixed') "
            "or contains(@style,'position:fixed')][1]")
        expect(overlay).to_be_visible()
        return overlay

    def expect_tasks_modal(self, overlay, name, text=None):
        expect(overlay).to_contain_text(f"关联任务 — {name}")
        if text:
            expect(overlay).to_contain_text(text)

    def close_tasks(self, overlay):
        overlay.get_by_role("button", name="关闭", exact=True).click()
        expect(overlay).to_be_hidden()
