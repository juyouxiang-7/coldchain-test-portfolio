from .base import BackendPage
from playwright.sync_api import expect


class UserPage(BackendPage):
    PATH = "/user.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name="新增用户")).to_be_visible()
        expect(self.page.locator(".user-card").first).to_be_visible()
        return self

    def open_expect_denied(self):
        self.page.goto(self.PATH)
        expect(self.page.get_by_text("无权限访问", exact=True)).to_be_visible()
        return self

    def card(self, username):
        return self.page.locator(".user-card").filter(has_text="@" + username)

    def expect_card_visible(self, username):
        expect(self.card(username)).to_be_visible()

    def expect_card_absent(self, username):
        expect(self.card(username)).to_have_count(0)

    @property
    def toast(self):
        return self.page.locator("div[style*='border-left']").last

    def expect_toast(self, text):
        expect(self.toast).to_contain_text(text)

    def search(self, keyword):
        self.page.locator("#searchKey").fill(keyword)
        with self.page.expect_response(
                lambda r: "/user/list" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="查询", exact=True).click()
        return resp.value.json()

    def _modal(self):
        return self.page.locator("#addUserModal")

    def open_add(self):
        self.page.get_by_role("button", name="新增用户").click()
        expect(self._modal()).to_be_visible()
        return self

    def fill_fields(self, username=None, real_name=None, password=None,
                    email=None, phone=None):
        modal = self._modal()
        if username is not None:
            modal.locator("#modalUsername").fill(username)
        if real_name is not None:
            modal.locator("#modalRealName").fill(real_name)
        if password is not None:
            modal.locator("#modalPassword").fill(password)
        if email is not None:
            modal.locator("#modalEmail").fill(email)
        if phone is not None:
            modal.locator("#modalPhone").fill(phone)

    def add(self, username, real_name, password, role_value="3",
            email="pw@test.com", phone="13800002222"):
        self.open_add()
        self.fill_fields(username, real_name, password, email, phone)
        self._modal().locator("#modalRoleId").select_option(role_value)
        with self.page.expect_response(
                lambda r: "/user/add" in r.url, timeout=10000) as resp:
            self._modal().locator("#modalSubmitBtn").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"新增用户失败: {body}"
        expect(self._modal()).to_be_hidden()
        # 列表按 10 条分页，新增用户未必落在第 1 页，卡片可见性由后续搜索用例校验
        self.expect_toast("添加成功")
        return body

    def submit_weak_password(self, message):
        self.open_add()
        self.fill_fields("pwweak", "弱密码用户", "abc123", "pw@test.com", "13800004444")
        self._modal().locator("#modalSubmitBtn").click()
        self.expect_toast(message)
        expect(self._modal()).to_be_visible()

    def submit_expect_reject(self, username, real_name, password):
        self.fill_fields(username, real_name, password)
        with self.page.expect_response(
                lambda r: "/user/add" in r.url, timeout=10000) as resp:
            self._modal().locator("#modalSubmitBtn").click()
        expect(self._modal()).to_be_visible()
        return resp.value.json()

    def close_modal(self):
        self._modal().get_by_role("button", name="取消", exact=True).click()
        expect(self._modal()).to_be_hidden()

    def edit(self, username, new_real_name):
        self.card(username).locator("button[onclick^='editUser']").click()
        modal = self._modal()
        expect(modal).to_be_visible()
        expect(modal.locator("#modalTitle")).to_have_text("编辑用户")
        modal.locator("#modalRealName").fill(new_real_name)
        with self.page.expect_response(
                lambda r: "/user/update" in r.url, timeout=10000) as resp:
            modal.locator("#modalSubmitBtn").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"修改用户失败: {body}"
        expect(modal).to_be_hidden()
        return body

    def delete(self, username, expect_ok=True):
        self.card(username).locator("button[onclick^='deleteUser']").click()
        btn = self.page.locator("#confirmDelete")
        expect(btn).to_be_visible()
        with self.page.expect_response(
                lambda r: "/user/delete/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            btn.click()
        body = resp.value.json()
        if expect_ok:
            assert body.get("code") == 200, f"删除用户失败: {body}"
            self.expect_card_absent(username)
        return body
