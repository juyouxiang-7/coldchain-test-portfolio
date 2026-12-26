from .base import BackendPage
import re
from playwright.sync_api import expect


class RolePage(BackendPage):
    PATH = "/role.html"

    def open(self):
        super().open()
        expect(self.page.get_by_role("button", name=re.compile("新增角色"))).to_be_visible()
        expect(self.page.locator(".card").first).to_be_visible()
        return self

    def open_expect_denied(self):
        self.page.goto(self.PATH)
        expect(self.page.get_by_text("无权限访问", exact=True)).to_be_visible()
        return self

    def card(self, name):
        return self.page.locator(".card").filter(has_text=name)

    def expect_card_visible(self, name, text=None):
        expect(self.card(name)).to_be_visible()
        if text:
            expect(self.card(name)).to_contain_text(text)

    def expect_card_absent(self, name):
        expect(self.card(name)).to_have_count(0)

    def expect_toast(self, text):
        expect(self.page.get_by_text(text).last).to_be_visible()

    def _overlay(self):
        return self.page.locator(
            "xpath=//div[(contains(@style,'z-index:200') or contains(@style,'z-index: 200')) "
            "and not(contains(@style,'z-index: 2000')) and not(contains(@style,'z-index:2000')) "
            "and not(contains(@class,'toast'))]")

    def _open_create(self):
        self.page.get_by_role("button", name=re.compile("新增角色")).click()
        overlay = self._overlay()
        expect(overlay).to_be_visible()
        return overlay

    def _check_perm(self, overlay, perm_code):
        item = overlay.locator("label.perm-checkbox-item").filter(has_text=perm_code)
        item.locator("input[type='checkbox']").check()

    def create(self, name, description="PW冒烟角色", code="", perm_codes=("biz:write",)):
        overlay = self._open_create()
        overlay.get_by_placeholder("如：超级管理员").fill(name)
        if code:
            overlay.get_by_placeholder(re.compile("如：ADMIN")).fill(code)
        overlay.get_by_placeholder("描述该角色的职责范围").fill(description)
        for pc in perm_codes:
            self._check_perm(overlay, pc)
        with self.page.expect_response(
                lambda r: "/role/add" in r.url, timeout=10000) as resp:
            overlay.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"新增角色失败: {body}"
        expect(overlay).to_be_hidden()
        self.expect_card_visible(name)
        return body

    def edit(self, name, new_desc=None, enable_perm=None):
        self.card(name).locator("button").nth(0).click()
        overlay = self._overlay()
        expect(overlay).to_be_visible()
        if new_desc is not None:
            overlay.get_by_placeholder("描述该角色的职责范围").fill(new_desc)
        if enable_perm:
            self._check_perm(overlay, enable_perm)
        with self.page.expect_response(
                lambda r: "/role/update" in r.url, timeout=10000) as resp:
            overlay.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"修改角色失败: {body}"
        expect(overlay).to_be_hidden()
        return body

    def delete(self, name):
        """原生 confirm 确认后删除；无论成功失败都返回响应体（失败弹窗仍在、toast 可见）"""
        self.page.once("dialog", lambda d: d.accept())
        with self.page.expect_response(
                lambda r: "/role/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            self.card(name).locator("button").nth(1).click()
        return resp.value.json()

    def expect_system_role_readonly(self, name):
        card = self.card(name)
        expect(card).to_contain_text("系统预设")
        expect(card.locator("button")).to_have_count(1)
