from .base import BackendPage
import re
from config import BASE_URL
from playwright.sync_api import expect


class GoodsPage(BackendPage):
    PATH = "/goods.html"

    def open(self):
        super().open()
        expect(self.page.locator("#goodsTableBody tr").first).to_be_visible()
        return self

    def row(self, name):
        return self.page.locator("#goodsTableBody tr").filter(has_text=name)

    def row_count(self):
        return self.page.locator("#goodsTableBody tr").count()

    def expect_data_rows(self, min_count=1):
        """列表已渲染出至少 min_count 行数据（只读角色直连页面时读得到数据）"""
        assert self.row_count() >= min_count, \
            f"商品列表应至少渲染 {min_count} 行，实际 {self.row_count()}"
        return self

    def _settle(self):
        self.page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    def _modal(self):
        return self.page.locator("#goodsModal")

    def search(self, keyword):
        self.page.locator("#searchKey").fill(keyword)
        with self.page.expect_response(
                lambda r: "/goods/list" in r.url, timeout=10000) as resp:
            self.page.get_by_role("button", name="查询", exact=True).click()
        assert resp.value.ok, f"商品列表查询失败: {resp.value.status}"
        self._settle()

    def create(self, name, goods_no, price=12.5, stock=30, temp=-18.0, supplier_label=None):
        self.page.get_by_role("button", name=re.compile("新增货物")).click()
        modal = self._modal()
        expect(modal).to_be_visible()
        self.page.locator("#modalGoodsName").fill(name)
        self.page.locator("#modalGoodsNo").fill(goods_no)
        self.page.locator("#modalGoodsCategory").select_option(label="水果")
        sup = self.page.locator("#modalSupplierId")
        if supplier_label:
            expect(sup.locator("option", has_text=supplier_label)).to_be_attached()
            sup.select_option(label=supplier_label)
        else:
            expect(sup.locator("option").nth(1)).to_be_attached()
            sup.select_option(index=1)
        self.page.locator("#modalStandardTemp").fill(str(temp))
        self.page.locator("#modalPrice").fill(str(price))
        self.page.locator("#modalStock").fill(str(stock))
        with self.page.expect_response(
                lambda r: "/goods/add" in r.url, timeout=10000) as resp:
            self.page.locator("#modalSubmitBtn").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"新增货物失败: {body}"
        expect(modal).to_be_hidden()

    def edit_price(self, name, price):
        self.row(name).locator("button[onclick^='editGoods']").click()
        modal = self._modal()
        expect(modal).to_be_visible()
        self.page.locator("#modalPrice").fill(str(price))
        with self.page.expect_response(
                lambda r: "/goods/update" in r.url, timeout=10000) as resp:
            self.page.locator("#modalSubmitBtn").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"修改货物失败: {body}"
        expect(modal).to_be_hidden()

    def delete(self, name):
        self.row(name).locator("button[title='删除']").click()
        confirm = self.page.locator("#confirmDelete")
        expect(confirm).to_be_visible()
        with self.page.expect_response(
                lambda r: "/goods/" in r.url and r.request.method == "DELETE",
                timeout=10000) as resp:
            confirm.click()
        body = resp.value.json()
        assert body.get("code") == 200, f"删除货物失败: {body}"
        expect(self.row(name)).to_have_count(0)

    def write_buttons(self, text="新增"):
        return self.page.locator("button", has_text=text)

    def expect_write_denied(self):
        """只读角色：所有含「新增」的按钮禁用并带无写权限提示，用户管理入口隐藏"""
        btns = self.write_buttons()
        expect(btns.first).to_be_visible()
        assert btns.count() > 0, "goods 页应有新增按钮"
        for i in range(btns.count()):
            b = btns.nth(i)
            expect(b).to_be_disabled()
            expect(b).to_have_attribute("title", re.compile("无写权限"))
        expect(self.page.locator("a[href='user.html']:visible")).to_have_count(0)

    def expect_write_allowed(self):
        """有 biz:write：新增按钮可用且无「无写权限」约束（g4 授权生效的 UI 面）"""
        btns = self.write_buttons()
        expect(btns.first).to_be_visible()
        assert btns.count() > 0, "goods 页应有新增按钮"
        for i in range(btns.count()):
            b = btns.nth(i)
            expect(b).to_be_enabled()
            title = b.get_attribute("title") or ""
            assert "无写权限" not in title, f"有 biz:write 后按钮仍提示无写权限: {title}"

    def api_add(self, payload):
        """绕过页面直接打新增接口，用于验证后端权限/参数校验"""
        resp = self.page.request.post(f"{BASE_URL}/goods/add", data=payload)
        return resp.json()

    def expire_and_fetch_list(self):
        """清 cookie 模拟会话过期后直访页面，再以原 cookie 上下文调列表接口"""
        self.page.context.clear_cookies()
        self.page.goto(self.PATH)
        self.page.wait_for_url("**/login.html", timeout=10000)
        return self.page.evaluate(
            "fetch('/goods/list', {credentials: 'include'}).then(r => r.json())")
