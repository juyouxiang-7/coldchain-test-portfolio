from .base import BackendPage
import re
import time
import uuid
from datetime import datetime
from playwright.sync_api import expect


class PurchasePage(BackendPage):
    PATH = "/purchase.html"
    PAGE_INFO_RE = re.compile(r"共\s*(\d+)\s*条.*?第\s*(\d+)\s*/\s*(\d+)\s*页")

    def open(self):
        super().open()
        expect(self.page.locator("tbody tr").first).to_be_visible()
        return self

    def row(self, order_no):
        return self.page.locator("tbody tr").filter(
            has=self.page.locator(f"strong:text-is('{order_no}')"))

    def row_count(self):
        return self.page.locator("tbody tr:has(td strong)").count()

    def status_text(self, order_no):
        return self.row(order_no).locator("td").nth(5).inner_text().strip()

    def pagination_info(self):
        info = self.page.locator("div").filter(
            has_text=re.compile(r"共\s*\d+\s*条")).last
        m = self.PAGE_INFO_RE.search(info.inner_text())
        assert m, f"分页条解析失败: {info.inner_text()!r}"
        return tuple(int(x) for x in m.groups())

    def _wait_page(self, target, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            if self.pagination_info()[1] == target:
                return
            self.page.wait_for_timeout(150)
        raise AssertionError(f"页码未变为 {target}，当前 {self.pagination_info()}")

    def _settle(self):
        # 等 Vue 把刚拿到的数据刷进 DOM：响应事件早于渲染，两帧后表格才更新
        self.page.evaluate(
            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    def _click_reloading(self, locator):
        # 列表操作（翻页/查询/切每页条数）都走 /purchase/page；点完等响应 + 渲染完成再返回，
        # 否则 Pagination 页码先变、表格后变，紧跟的 row_count 断言会读到上一页的行
        with self.page.expect_response(
                lambda r: "/purchase/page" in r.url, timeout=10000) as resp:
            locator.click()
        resp.value.finished()
        self._settle()

    def _page_btn(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    @property
    def prev_button(self):
        return self._page_btn("上一页")

    @property
    def next_button(self):
        return self._page_btn("下一页")

    def expect_prev_disabled(self):
        expect(self.prev_button).to_be_disabled()

    def expect_next_disabled(self):
        expect(self.next_button).to_be_disabled()

    def expect_no_load_error(self):
        expect(self.page.get_by_text("加载失败")).to_have_count(0)

    def click_next(self):
        before = self.pagination_info()[1]
        btn = self.next_button
        expect(btn).to_be_enabled()
        self._click_reloading(btn)
        self._wait_page(before + 1)

    def change_page_size(self, size):
        sel = self.page.locator("select:has(option[value='50'])")
        with self.page.expect_response(
                lambda r: "/purchase/page" in r.url, timeout=10000) as resp:
            sel.select_option(str(size))
        resp.value.finished()
        self._settle()
        end = time.time() + 10
        while time.time() < end:
            total, cur, pages = self.pagination_info()
            if cur == 1 and self.row_count() == min(size, total):
                return total, cur, pages
            self.page.wait_for_timeout(150)
        raise AssertionError(
            f"切换 {size} 条/页未刷新: info={self.pagination_info()}, rows={self.row_count()}")

    def create_order(self, remark="PW冒烟"):
        order_no = f"PW{int(time.time() * 1000)}{uuid.uuid4().hex[:3].upper()}"
        self.page.get_by_role("button", name="新建采购单").click()
        expect(self.page.get_by_placeholder("请输入订单编号")).to_be_visible()
        supplier = self.page.locator("label:has-text('供应商') + select")
        warehouse = self.page.locator("label:has-text('入库仓库') + select")
        expect(supplier.locator("option").nth(1)).to_be_attached()
        expect(warehouse.locator("option").nth(1)).to_be_attached()
        self.page.get_by_placeholder("请输入订单编号").fill(order_no)
        supplier.select_option(index=1)
        warehouse.select_option(index=1)
        self.page.locator("label:has-text('下单时间') + input").fill(
            datetime.now().strftime("%Y-%m-%dT%H:%M"))
        self.page.locator("textarea[placeholder='选填']").fill(remark)
        self.page.get_by_role("button", name="保存", exact=True).click()
        self.expect_toast("添加成功")
        expect(self.row(order_no)).to_be_visible()
        return order_no

    def submit_incomplete_order(self, order_no):
        """只填订单号就保存：必填校验应拦下、弹窗不关闭，取消后关闭"""
        self.page.get_by_role("button", name="新建采购单").click()
        order_input = self.page.get_by_placeholder("请输入订单编号")
        expect(order_input).to_be_visible()
        order_input.fill(order_no)
        self.page.get_by_role("button", name="保存", exact=True).click()
        self.expect_toast("必填")
        self.page.get_by_role("button", name="取消", exact=True).click()
        expect(order_input).to_be_hidden()

    def search(self, keyword):
        self.page.get_by_placeholder("搜索订单编号或供应商...").fill(keyword)
        self._click_reloading(self.page.get_by_role("button", name="查询", exact=True))

    def update_remark(self, order_no, remark):
        self.row(order_no).get_by_title("编辑").click()
        textarea = self.page.locator("textarea[placeholder='选填']")
        expect(textarea).to_be_visible()
        textarea.fill(remark)
        self.page.get_by_role("button", name="保存", exact=True).click()
        self.expect_toast("修改成功")

    def update_status(self, order_no, status_label):
        """编辑弹窗改订单状态并保存：0→1 走「确认订单」专属路径（自动排运输任务+报关单）"""
        self.row(order_no).get_by_title("编辑").click()
        sel = self.page.locator("label:text-is('状态') + select")
        expect(sel).to_be_visible()
        sel.select_option(label=status_label)
        with self.page.expect_response(
                lambda r: "/purchase/update" in r.url, timeout=15000) as resp:
            self.page.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"更新订单状态失败: {body}"
        expect(self.page.get_by_placeholder("请输入订单编号")).to_be_hidden()

    def expect_modal_open(self):
        expect(self.page.get_by_placeholder("请输入订单编号")).to_be_visible()

    def cancel_modal(self):
        self.page.get_by_role("button", name="取消", exact=True).click()
        expect(self.page.get_by_placeholder("请输入订单编号")).to_be_hidden()

    def update_status_expect_reject(self, order_no, status_label):
        """编辑弹窗改状态保存：预期被业务拒绝（如未支付确认），返回响应体；弹窗保持打开"""
        self.row(order_no).get_by_title("编辑").click()
        sel = self.page.locator("label:text-is('状态') + select")
        expect(sel).to_be_visible()
        sel.select_option(label=status_label)
        with self.page.expect_response(
                lambda r: "/purchase/update" in r.url, timeout=15000) as resp:
            self.page.get_by_role("button", name="保存", exact=True).click()
        return resp.value.json()

    def delete_order(self, order_no):
        self.toast_gone()
        self.row(order_no).get_by_title("删除").click()
        self.page.get_by_role("button", name="确认删除", exact=True).click()
        expect(self.row(order_no)).to_have_count(0)
