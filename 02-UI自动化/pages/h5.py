import re

from playwright.sync_api import expect


class H5LoginPage:
    PATH = "/m/login.html"

    def __init__(self, page):
        self.page = page

    def open(self):
        self.page.goto(self.PATH)
        return self

    def switch_role(self, role_text):
        self.page.locator(".tabs .tab", has_text=role_text).first.click()

    def fill(self, username, password):
        self.page.locator(".card .field", has_text="用户名").locator("input").fill(username)
        self.page.locator(".card .field", has_text="密码").locator("input").fill(password)

    def submit(self):
        self.page.locator(".card button.btn").click()

    @property
    def toast(self):
        return self.page.locator(".toast")

    def expect_toast(self, text):
        expect(self.toast).to_contain_text(text)

    def login_customer(self, username, password):
        self.switch_role("客户")
        self.fill(username, password)
        self.submit()
        self.page.wait_for_url("**/m/index.html", timeout=15000)
        return self

    def login_staff(self, role_text, username, password, home_file):
        self.switch_role(role_text)
        self.fill(username, password)
        self.submit()
        self.page.wait_for_url(f"**/m/{home_file}", timeout=15000)
        return self

    def expect_on(self, fragment):
        """当前页面 URL 应包含 fragment（用于登录/跳转落点断言）"""
        expect(self.page).to_have_url(re.compile(re.escape(fragment)))
        return self


class H5IndexPage:
    PATH = "/m/index.html"

    def __init__(self, page):
        self.page = page

    def submit_order(self, goods_name, qty=5):
        card = (self.page.locator(".card")
                .filter(has=self.page.locator("span", has_text=goods_name))
                .filter(has=self.page.get_by_role("button", name="立即下单"))
                .first)
        card.get_by_role("button", name="立即下单").click()
        qty_input = self.page.locator("label:has-text('购买数量') + input")
        expect(qty_input).to_be_visible()
        qty_input.fill(str(qty))
        self.page.get_by_role("button", name="确认下单").click()
        self.page.wait_for_url("**/m/orders.html", timeout=15000)

    def submit_order_double_click(self, goods_name, qty=1):
        """在同一事件循环内连点两次「确认下单」，用于验证前端 submitting 防重"""
        card = (self.page.locator(".card")
                .filter(has=self.page.locator("span", has_text=goods_name))
                .filter(has=self.page.get_by_role("button", name="立即下单"))
                .first)
        card.get_by_role("button", name="立即下单").click()
        qty_input = self.page.locator("label:has-text('购买数量') + input")
        expect(qty_input).to_be_visible()
        qty_input.fill(str(qty))
        btn = self.page.get_by_role("button", name="确认下单")
        btn.evaluate("el => { el.click(); el.click(); }")
        self.page.wait_for_url("**/m/orders.html", timeout=15000)

    def expect_loaded(self):
        expect(self.page.get_by_text("我的订单").first).to_be_visible()


class H5DriverPage:
    PATH = "/m/driver.html"

    def __init__(self, page):
        self.page = page

    def _card(self, task_no):
        return self.page.locator(".card").filter(has_text=task_no)

    def _open_task(self, task_no):
        card = self._card(task_no)
        expect(card).to_be_visible()
        card.click()

    def depart(self, task_no):
        self._open_task(task_no)
        self.page.get_by_role("button", name=re.compile("确认出发")).click()
        self.page.locator("#ca-ok").click()
        expect(self.page.locator(".toast").filter(has_text="出发成功")).to_be_visible()

    def arrive(self, task_no):
        expect(self._card(task_no)).to_contain_text("运输中")
        self._open_task(task_no)
        self.page.get_by_role("button", name=re.compile("确认到达")).click()
        self.page.locator("#ca-ok").click()
        expect(self.page.locator(".toast").filter(has_text="到达成功")).to_be_visible()

    def expect_driver_loaded(self, driver_name):
        expect(self.page.locator("body")).to_contain_text(driver_name)

    # ---------- 温控上报（任务运输中，任务详情弹层内） ----------
    def _temp_input(self):
        return (self.page.locator("div.field")
                .filter(has=self.page.locator("label", has_text="当前温度"))
                .locator("input").first)

    def _humidity_input(self):
        return (self.page.locator("div.field")
                .filter(has=self.page.locator("label", has_text="当前湿度"))
                .locator("input").first)

    def _report_btn(self):
        return self.page.get_by_role("button", name="上报温度", exact=True)

    def open_temp_form(self, task_no):
        self._open_task(task_no)
        expect(self._report_btn()).to_be_visible()

    def fill_temperature(self, temp, humidity=None):
        self._temp_input().fill(str(temp))
        if humidity is not None:
            self._humidity_input().fill(str(humidity))

    def report_temperature_ok(self, task_no, temp, humidity=None):
        self.open_temp_form(task_no)
        self.fill_temperature(temp, humidity=humidity)
        self._report_btn().click()
        expect(self.page.locator(".toast").filter(has_text="温控上报成功").first).to_be_visible()

    def report_temperature_out_of_range(self, task_no, temp):
        self.open_temp_form(task_no)
        self.fill_temperature(temp)
        expect(self.page.get_by_text("该温度越界，将自动生成异常单")).to_be_visible()
        self._report_btn().click()
        self.page.locator("#ca-ok").click()
        expect(self.page.locator(".toast").filter(has_text="温度越界").first).to_be_visible()

    def submit_temperature_without_value(self, task_no):
        self.open_temp_form(task_no)
        self._report_btn().click()
        expect(self.page.locator(".toast").filter(has_text="请输入温度").first).to_be_visible()

    # ---------- 异常上报（G4） ----------
    def _ensure_exc_form(self, task_no):
        btn = self.page.get_by_role("button", name="提交异常", exact=True)
        if not (btn.count() and btn.is_visible()):
            self._open_task(task_no)
        expect(btn).to_be_visible()
        return btn

    def submit_exception_without_desc(self, task_no):
        self._ensure_exc_form(task_no).click()
        expect(self.page.locator(".toast").filter(has_text="请填写异常描述").first).to_be_visible()

    def submit_exception(self, task_no, desc, exc_type=None):
        self._ensure_exc_form(task_no)
        if exc_type:
            sel = (self.page.locator("div.field")
                   .filter(has=self.page.locator("label", has_text="异常类型"))
                   .locator("select"))
            sel.select_option(label=exc_type)
        self.page.get_by_placeholder("简述情况").fill(desc)
        self.page.get_by_role("button", name="提交异常", exact=True).click()
        expect(self.page.locator(".toast").filter(has_text="异常上报成功").first).to_be_visible()

    # ---------- 消息中心（G5） ----------
    def _bell(self):
        return self.page.locator("xpath=//div[contains(@class,'navbar')]//span[contains(text(),'🔔')]")

    def unread_badge_text(self):
        badge = self._bell().locator("span")
        if badge.count() == 0:
            return ""
        return badge.first.inner_text().strip()

    def expect_badge(self, count):
        """未读红点：count>0 时角标文案等于 count，count=0 时角标消失"""
        badge = self._bell().locator("span")
        if count <= 0:
            expect(badge).to_have_count(0)
        else:
            expect(badge.first).to_have_text(str(count))

    def expect_messages_closed(self):
        expect(self.page.get_by_text("消息中心", exact=False)).to_have_count(0)

    def open_messages(self):
        self._bell().click()
        expect(self.page.get_by_text("消息中心", exact=False).first).to_be_visible()

    def expect_message(self, title, content=None):
        expect(self.page.locator(".card").filter(has_text=title).first).to_be_visible()
        if content is not None:
            expect(self.page.get_by_text(content, exact=False).first).to_be_visible()
        return self

    def open_message_task(self, title, task_id=None):
        """点消息中心的消息；给 task_id 时同时校验触发对应任务详情接口并返回其响应体"""
        card = self.page.locator(".card").filter(has_text=title).first
        if task_id is None:
            card.click()
            return None
        with self.page.expect_response(
                lambda r: f"/m/driver/task/{task_id}" in r.url, timeout=10000) as resp:
            card.click()
        body = resp.value.json()
        assert body.get("code") == 200, f"点击消息未加载对应任务详情: {body}"
        return body

    def expect_exception_form_visible(self):
        expect(self.page.get_by_role("button", name="提交异常", exact=True)).to_be_visible()
        return self

    def close_messages(self):
        self.page.get_by_text("关闭", exact=True).last.click()


class H5OrdersPage:
    PATH = "/m/orders.html"

    def __init__(self, page):
        self.page = page

    def open(self):
        self.page.goto(self.PATH)
        expect(self.page.get_by_placeholder(re.compile("搜索单号"))).to_be_visible()
        return self

    def card(self, order_no):
        return self.page.locator(".card").filter(has_text=order_no)

    def search(self, text):
        self.page.get_by_placeholder(re.compile("搜索单号")).fill(text)

    def filter_status(self, label):
        self.page.get_by_role("button", name=label, exact=True).click()

    def receive(self, order_no, dialogs=None):
        """订单卡「确认收货」：原生 confirm + 成功后 alert，两次都接受；dialogs 传入时收集弹窗文案"""
        card = self.card(order_no)
        expect(card).to_be_visible()
        if dialogs is None:
            self.page.on("dialog", lambda d: d.accept())
        else:
            self.page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))
        card.get_by_role("button", name=re.compile("确认收货")).click()

    def expect_status(self, order_no, text):
        expect(self.card(order_no).locator(".tag")).to_have_text(text)

    def expect_card(self, order_no, visible=True):
        if visible:
            expect(self.card(order_no)).to_be_visible()
        else:
            expect(self.card(order_no)).to_have_count(0)


class H5OrderDetailPage:
    PATH = "/m/order-detail.html"

    def __init__(self, page):
        self.page = page

    def open(self, order_id):
        self.page.goto(f"{self.PATH}?id={order_id}")
        expect(self.page.get_by_text("商品明细")).to_be_visible()
        return self

    def pay(self):
        """模拟支付：原生 confirm → 成功后 toast「支付成功（模拟）」"""
        self.page.once("dialog", lambda d: d.accept())
        self.page.get_by_role("button", name=re.compile("立即支付")).click()
        expect(self.page.locator(".toast").filter(has_text="支付成功").first).to_be_visible()

    def cancel(self):
        """取消订单：原生 confirm → 成功后 toast「订单已取消…」"""
        self.page.once("dialog", lambda d: d.accept())
        self.page.get_by_role("button", name="取消订单", exact=True).click()
        expect(self.page.locator(".toast").filter(has_text="订单已取消").first).to_be_visible()

    # ---------- 运输跟踪与温度轨迹（C 端订单详情） ----------
    def expect_tracking(self, task_no):
        card = self.page.locator(".card").filter(has_text="运输跟踪")
        expect(card).to_contain_text(task_no)
        expect(card).to_contain_text("任务状态")
        return self

    def temp_nodes(self):
        return (self.page.locator(".card").filter(has_text="冷链温度轨迹")
                .locator(".timeline .node"))

    def expect_temp_nodes(self, n):
        expect(self.temp_nodes()).to_have_count(n)

    def expect_temp_chart_visible(self):
        expect(self.page.locator("#tempChart canvas").first).to_be_visible(timeout=10000)


class H5SupplierPage:
    PATH = "/m/supplier.html"

    def __init__(self, page):
        self.page = page

    def expect_loaded(self):
        expect(self.page.locator(".tab", has_text="我的商品")).to_be_visible()
        return self

    def open(self):
        self.page.goto(self.PATH)
        return self.expect_loaded()

    def goods_card(self, name):
        return self.page.locator(".card").filter(has_text=name)

    def switch_orders(self):
        with self.page.expect_response(
                lambda r: "/m/supplier/orders" in r.url, timeout=10000) as resp:
            self.page.locator(".tabs .tab", has_text="收到的订单").click()
        assert resp.value.json().get("code") == 200, "供应商订单列表加载失败"
        return self

    def edit_goods(self, name, price=None, stock=None):
        card = self.goods_card(name)
        expect(card).to_be_visible()
        card.get_by_role("button", name="改价/补货").click()
        if price is not None:
            self.page.locator("div.field").filter(
                has=self.page.locator("label", has_text="价格")).locator("input").fill(str(price))
        if stock is not None:
            self.page.locator("div.field").filter(
                has=self.page.locator("label", has_text="库存")).locator("input").fill(str(stock))
        with self.page.expect_response(
                lambda r: "/m/supplier/goods/" in r.url and r.url.endswith("/update"),
                timeout=10000) as resp:
            self.page.get_by_role("button", name="保存", exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"供应商改价/补货失败: {body}"

    def toggle_goods(self, name, action_label):
        with self.page.expect_response(
                lambda r: "/m/supplier/goods/" in r.url and r.url.endswith("/status"),
                timeout=10000) as resp:
            self.goods_card(name).get_by_role("button", name=action_label, exact=True).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"供应商上下架失败: {body}"

    def expect_goods_status(self, name, text):
        expect(self.goods_card(name).locator(".tag")).to_have_text(text)

    def accept_order(self, order_no):
        card = self.page.locator(".card").filter(has_text=order_no)
        expect(card).to_be_visible()
        with self.page.expect_response(
                lambda r: "/m/supplier/order/" in r.url and r.url.endswith("/accept"),
                timeout=10000) as resp:
            card.get_by_role("button", name=re.compile("确认接单")).click()
        body = resp.value.json()
        assert body.get("code") == 200, f"供应商接单失败: {body}"
        expect(self.page.locator(".toast").filter(has_text="已确认接单").first).to_be_visible()
        expect(card).to_contain_text("接单确认")

    def reject_order(self, order_no, reason):
        card = self.page.locator(".card").filter(has_text=order_no)
        expect(card).to_be_visible()
        self.page.once("dialog", lambda d: d.accept(reason))
        with self.page.expect_response(
                lambda r: "/m/supplier/order/" in r.url and r.url.endswith("/reject"),
                timeout=10000) as resp:
            card.get_by_role("button", name="拒单", exact=True).click()
            self.page.locator("#ca-ok").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"供应商拒单失败: {body}"
        expect(self.page.locator(".toast").filter(has_text="已拒单").first).to_be_visible()

    def summary_card(self):
        return self.page.locator(".card").filter(has_text="结算汇总")

    def summary_text(self):
        card = self.summary_card()
        expect(card).to_be_visible()
        return card.inner_text()

    def expect_summary_contains(self, text):
        expect(self.summary_card()).to_contain_text(text)


class H5CustomsPage:
    PATH = "/m/customs.html"

    def __init__(self, page):
        self.page = page

    def expect_loaded(self):
        expect(self._filter_bar().get_by_role("button", name="待报关", exact=True)).to_be_visible()
        return self

    def open(self):
        self.page.goto(self.PATH)
        return self.expect_loaded()

    def card(self, decl_no):
        return self.page.locator(".card").filter(has_text=decl_no)

    def _filter_bar(self):
        # 状态筛选条：唯一一个同时含「全部/待报关/报关中/放行/受阻」按钮的卡片（卡片内也有「放行」动作按钮）
        return self.page.locator(".card").filter(
            has=self.page.get_by_role("button", name="全部", exact=True))

    def filter(self, label):
        self._filter_bar().get_by_role("button", name=label, exact=True).click()

    def expect_card_contains(self, decl_no, text):
        expect(self.card(decl_no)).to_contain_text(text)

    def expect_action_button(self, decl_no, label):
        expect(self.card(decl_no).get_by_role("button", name=label, exact=True)).to_be_visible()

    def advance(self, decl_no, label):
        """推进报关（开始报关/放行）：页面内确认弹窗 #ca-ok，成功后提示「已推进为：…」"""
        card = self.card(decl_no)
        expect(card).to_be_visible()
        with self.page.expect_response(
                lambda r: "/m/customs/declaration/" in r.url and r.url.endswith("/status"),
                timeout=10000) as resp:
            card.get_by_role("button", name=label, exact=True).click()
            self.page.locator("#ca-ok").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"报关推进失败: {body}"
        expect(self.page.locator(".toast").filter(has_text=body.get("msg") or "").first).to_be_visible()
        return body

    def reject(self, decl_no, reason):
        """驳回报关单：原生 prompt 填原因 → 页面内确认弹窗 → 状态变为报关受阻(3)"""
        card = self.card(decl_no)
        expect(card).to_be_visible()
        self.page.once("dialog", lambda d: d.accept(reason))
        with self.page.expect_response(
                lambda r: "/m/customs/declaration/" in r.url and r.url.endswith("/status"),
                timeout=10000) as resp:
            card.get_by_role("button", name="驳回", exact=True).click()
            self.page.locator("#ca-ok").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"报关驳回失败: {body}"
        expect(self.page.locator(".toast").filter(has_text="已驳回").first).to_be_visible()
        return body

    def reopen(self, decl_no):
        """驳回报关单后重新发起（3→0）：页面内确认弹窗"""
        card = self.card(decl_no)
        expect(card.get_by_role("button", name=re.compile("重新发起报关"))).to_be_visible()
        with self.page.expect_response(
                lambda r: "/m/customs/declaration/" in r.url and r.url.endswith("/status"),
                timeout=10000) as resp:
            card.get_by_role("button", name=re.compile("重新发起报关")).click()
            self.page.locator("#ca-ok").click()
        body = resp.value.json()
        assert body.get("code") == 200, f"重新发起报关失败: {body}"
        expect(self.page.locator(".toast").filter(has_text="已重新发起").first).to_be_visible()
        return body


class H5RegisterStaffPage:
    PATH = "/m/register.html"

    def __init__(self, page):
        self.page = page

    def open(self):
        self.page.goto(self.PATH)
        expect(self.page.get_by_role("button", name="开通账号")).to_be_visible()
        return self

    def choose_role(self, label):
        self.page.locator("select").first.select_option(label=label)

    def submit(self, ref_id, username, password):
        self.page.get_by_placeholder("如 1").fill(str(ref_id))
        self.page.get_by_placeholder("3-20位字符").fill(username)
        self.page.get_by_placeholder("6-20位").fill(password)
        self.page.get_by_role("button", name="开通账号").click()

    @property
    def toast(self):
        return self.page.locator(".toast").last

    def expect_toast(self, text):
        expect(self.toast).to_contain_text(text)

    def expect_login_redirect(self, timeout=10000):
        expect(self.page).to_have_url(re.compile(r"/m/login\.html"), timeout=timeout)
        return self


class H5StaffHomePage:
    PATH = "/m/staff-home.html"

    def __init__(self, page):
        self.page = page

    def open(self):
        self.page.goto(self.PATH)
        expect(self.page.locator(".navbar")).to_be_visible()
        return self

    def expect_identity(self, role_name, user_name):
        expect(self.page.get_by_text(re.compile(rf"{role_name}\s*·\s*{user_name}"))).to_be_visible()
        expect(self.page.get_by_text(re.compile("角色标识："))).to_be_visible()

    def expect_redirecting(self):
        expect(self.page.get_by_text("即将跳转…")).to_be_visible()

    def expect_not_redirecting(self):
        expect(self.page.get_by_text("即将跳转…")).to_have_count(0)

    def stay(self):
        self.page.get_by_role("button", name="留在此页").click()
        expect(self.page.get_by_text("即将跳转…")).to_be_hidden()
        return self

    def expect_stays(self, wait_ms=0, message="应停留在员工首页"):
        if wait_ms:
            self.page.wait_for_timeout(wait_ms)
        assert "/m/staff-home.html" in self.page.url, f"{message}: {self.page.url}"
        return self

    def expect_auto_redirect(self, home_file, timeout=8000):
        self.page.wait_for_url(f"**/m/{home_file}", timeout=timeout)
        return self

    def expect_login_redirect(self, timeout=10000):
        expect(self.page).to_have_url(re.compile(r"/m/login\.html"), timeout=timeout)
        return self

    def logout(self):
        self.page.locator(".navbar").get_by_text("退出", exact=True).click()


class H5TracePage:
    PATH = "/m/trace.html"

    def __init__(self, page):
        self.page = page

    def open(self, task_no=None):
        url = self.PATH + (f"?taskNo={task_no}" if task_no else "")
        self.page.goto(url)
        expect(self.page.get_by_placeholder("如 T20261114001")).to_be_visible()
        return self

    def search_empty(self):
        self.page.get_by_role("button", name=re.compile(r"^查\s*询$")).click()

    def nodes(self):
        return self.page.locator(".timeline .node")

    def expect_nodes(self, n):
        expect(self.nodes()).to_have_count(n)

    def titles(self):
        return [t.strip() for t in self.page.locator(".timeline .node .t").all_inner_texts()]

    def expect_bad_nodes(self, n):
        expect(self.page.locator(".timeline .node.bad")).to_have_count(n)

    def expect_task(self, cargo_type, task_no):
        expect(self.page.get_by_text(cargo_type).first).to_be_visible()
        expect(self.page.get_by_text(task_no).first).to_be_visible()

    def expect_not_found(self):
        expect(self.page.get_by_text("未找到该任务或无权查看")).to_be_visible()

    def expect_empty_traces(self):
        expect(self.page.get_by_text("该任务暂无温控溯源记录")).to_be_visible()

    def expect_toast(self, text):
        expect(self.page.locator(".toast").last).to_contain_text(text)


class H5WarehousePage:
    PATH = "/m/warehouse.html"

    def __init__(self, page):
        self.page = page

    def open(self):
        self.page.goto(self.PATH)
        return self

    def expect_login_redirect(self, timeout=10000):
        expect(self.page).to_have_url(re.compile(r"/m/login\.html"), timeout=timeout)
        return self

    def expect_board(self):
        expect(self.page.get_by_text(re.compile("在途任务"))).to_be_visible()
        expect(self.page.get_by_text(re.compile("待出发任务"))).to_be_visible()

    def row(self, text):
        return self.page.locator(".card .row").filter(has_text=text)

    def expect_task(self, cargo_type, tag_text=None):
        row = self.row(cargo_type)
        expect(row.first).to_be_visible()
        if tag_text:
            expect(row.locator(".tag").first).to_contain_text(tag_text)

    def expect_load_failed(self):
        expect(self.page.get_by_text(re.compile("看板加载失败"))).to_be_visible()
