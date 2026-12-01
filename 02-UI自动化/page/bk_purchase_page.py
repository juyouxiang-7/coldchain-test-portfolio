# -*- coding: utf-8 -*-
"""采购订单管理页面 PO（列表 + 新建/编辑弹窗 + 状态流转 + 删除）"""
import time as _time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BackendPurchase(BasePage):
    """采购订单管理页面（列表 + 新建/编辑采购单弹窗）

    与 task 页面结构差异：
    - toast 是 div.toast > span（无 toast-message class）
    - 确认删除层与编辑弹窗均无 id/class，用 z-index 区分（1500 / 1000）
    - 搜索/状态筛选是 computed 实时过滤（handleSearch 为空函数，无需点查询）
    """

    URL = BASE_URL + "purchase.html"

    # ================= 列表页元素 =================
    NEW_ORDER_BTN = (By.XPATH, "//button[contains(normalize-space(.),'新建采购单')]")
    SEARCH_INPUT = (By.XPATH, "//input[@placeholder='搜索订单编号或供应商...']")
    STATUS_FILTER = (By.XPATH, "//select[option[text()='全部状态']]")
    QUERY_BTN = (By.XPATH, "//button[contains(text(),'查询')]")
    RESET_BTN = (By.XPATH, "//button[contains(text(),'重置')]")
    ORDER_ROWS = (By.XPATH, "//tbody/tr[td[1]/strong]")  # 只数数据行，空状态行(无strong)不计

    # ================= 新建/编辑弹窗元素 =================
    MODAL_TITLE = (By.XPATH, "//span[contains(.,'采购单')]")  # 新建采购单/编辑采购单
    ORDER_NO_INPUT = (By.XPATH, "//label[contains(.,'订单编号')]/following-sibling::input")
    SUPPLIER_SELECT = (By.XPATH, "//label[contains(.,'供应商')]/following-sibling::select")
    SUPPLIER_OPTIONS = (By.XPATH, "//label[contains(.,'供应商')]/following-sibling::select/option")
    WAREHOUSE_SELECT = (By.XPATH, "//label[contains(.,'入库仓库')]/following-sibling::select")
    WAREHOUSE_OPTIONS = (By.XPATH, "//label[contains(.,'入库仓库')]/following-sibling::select/option")
    AMOUNT_INPUT = (By.XPATH, "//label[contains(.,'订单金额')]/following-sibling::input")
    CURRENCY_SELECT = (By.XPATH, "//label[contains(.,'币种')]/following-sibling::select")
    ORDER_TIME_INPUT = (By.XPATH, "//label[contains(.,'下单时间')]/following-sibling::input")
    STATUS_SELECT = (By.XPATH, "//label[contains(.,'状态')]/following-sibling::select")
    REMARK_TEXTAREA = (By.XPATH, "//label[contains(.,'备注')]/following-sibling::textarea")
    # 弹窗打开时全页唯一（页面无其他'保存'按钮）；确认删除层无此按钮
    SAVE_BTN = (By.XPATH, "//button[contains(text(),'保存')]")
    # 弹窗与确认删除层不会同时打开，'取消'按钮在场景中全页唯一
    CANCEL_BTN = (By.XPATH, "//button[contains(text(),'取消')]")

    # ================= Toast（div.toast > span，无 toast-message class） =================
    TOAST_MSG = (By.XPATH, "//div[contains(@class,'toast')]/span")

    # ================= 表格相关元素 =================
    LAST_ROW_ORDER_NO = (By.XPATH, "//tbody/tr[last()]/td[1]/strong")
    LAST_ROW_STATUS = (By.XPATH, "//tbody/tr[last()]/td[6]/span")
    # RQ-04 B 起列表按 id desc 排序（最新在前）→ 新建单在首行，读末行的用例需改用首行
    FIRST_ROW_ORDER_NO = (By.XPATH, "//tbody/tr[1]/td[1]/strong")
    FIRST_ROW_STATUS = (By.XPATH, "//tbody/tr[1]/td[6]/span")
    ROW_STATUS_TEXTS = (By.XPATH, "//tbody/tr/td[6]/span")

    # ================= 确认删除层 =================
    # 删除确认层打开时全页唯一（按钮文本'确认删除'；标题是 div 不会误匹配）
    CONFIRM_DELETE_OK = (By.XPATH, "//button[contains(.,'确认删除')]")
    # 确认层打开时编辑弹窗未打开，'取消'按钮全页唯一
    CONFIRM_DELETE_CANCEL = (By.XPATH, "//button[contains(text(),'取消')]")

    # ================= 列表页方法 =================
    def open_url(self):
        self.driver.get(self.URL)

    def click_new_order(self):
        self.click(self.NEW_ORDER_BTN)

    def search(self, keyword):
        """输入关键字后点查询触发过滤（2026-11-17 改为暂存变量模式：input 只写 searchInput，
        点查询才写入 filters.keyword 触发 computed 过滤）"""
        self.input(self.SEARCH_INPUT, keyword)
        self.click(self.QUERY_BTN)
        _time.sleep(0.5)

    def filter_status(self, status_text):
        """选择状态下拉后点查询触发过滤（同上暂存变量模式）"""
        self.select_dropdown(self.STATUS_FILTER, status_text)
        self.click(self.QUERY_BTN)
        _time.sleep(0.5)

    def get_order_row_count(self):
        return len(self.findElements(self.ORDER_ROWS))

    # ================= 覆写 input：兼容 Vue 双向绑定 =================
    def input(self, locator, value):
        """
        number/datetime-local 等类型用原生 send_keys 不触发 Vue v-model，
        改走 JS 设值 + 派发 input/change 事件（与 task 页同一套方案）。
        """
        el = self.findElement(locator)
        input_type = (el.get_attribute("type") or "").lower()
        if input_type in ("number", "datetime-local", "date", "time"):
            self.driver.execute_script(
                "const el=arguments[0]; el.value=arguments[1];"
                "el.dispatchEvent(new Event('input', {bubbles:true}));"
                "el.dispatchEvent(new Event('change', {bubbles:true}));",
                el, str(value),
            )
        else:
            try:
                el.clear()
            except Exception:
                pass
            el.send_keys(str(value))

    # ================= 弹窗操作 =================
    def input_order_no(self, order_no):
        self.input(self.ORDER_NO_INPUT, order_no)

    def select_supplier(self, supplier_name):
        self.select_dropdown(self.SUPPLIER_SELECT, supplier_name)

    def select_warehouse(self, warehouse_name):
        self.select_dropdown(self.WAREHOUSE_SELECT, warehouse_name)

    def input_amount(self, amount):
        self.input(self.AMOUNT_INPUT, amount)

    def select_currency(self, currency):
        """选择币种：注意传 option 完整文本（如 'USD 美元'），select_by_visible_text 是精确匹配"""
        self.select_dropdown(self.CURRENCY_SELECT, currency)

    def input_order_time(self, order_time):
        self.input(self.ORDER_TIME_INPUT, order_time)

    def select_status(self, status_text, retries=3):
        """Selenium Select 类原生操作偶发不触发 Vue v-model 更新（UI 回归 2026-11-21 实证：
        状态改动未生效导致确认路径未触发）。
        策略：Selenium click option（真实鼠标事件链）为主 + 读回校验重试；遮挡时 JS 兜底"""
        import time as _t
        from selenium.webdriver.common.by import By as _By
        value_map = {'待确认': 0, '已确认': 1, '运输中': 2, '已签收': 3, '已取消': 4}
        v = value_map.get(status_text)
        assert v is not None, f'未知状态文案: {status_text}'
        last = None
        for _ in range(retries):
            el = self.findElement(self.STATUS_SELECT)
            try:
                opt = el.find_element(_By.XPATH, ".//option[@value='%d']" % v)
                self.click(opt)
            except Exception:
                self.driver.execute_script(
                    "const el = arguments[0], val = arguments[1];"
                    "el.value = String(val);"
                    "el.dispatchEvent(new Event('input', {bubbles: true}));"
                    "el.dispatchEvent(new Event('change', {bubbles: true}));",
                    el, v)
            _t.sleep(0.3)
            if el.get_attribute('value') == str(v):
                return
            last = '点击后值未保持'
            _t.sleep(0.5)
        raise RuntimeError(f'状态下拉设值未生效（{retries} 次重试后仍 {last}）: {status_text}')

    def input_remark(self, remark):
        self.input(self.REMARK_TEXTAREA, remark)

    def click_save(self):
        self.click(self.SAVE_BTN)

    def click_cancel(self):
        self.click(self.CANCEL_BTN)

    def is_modal_open(self):
        return self.isElementExist(self.MODAL_TITLE)

    # ================= 下拉真实选项（测试数据来自真实系统） =================
    def _wait_options_loaded(self, option_locator, timeout=10):
        """等待弹窗下拉的异步数据 option 加载完成。

        弹窗打开后 suppliers/warehouses 由 axios 异步拉取，静态"请选择"
        option 一开始就在 DOM 里——不等数据 option 就取值会拿到空串（假失败）。
        """
        from selenium.webdriver.support.ui import WebDriverWait
        WebDriverWait(self.driver, timeout).until(
            lambda d: any((o.get_attribute("value") or "").strip() and (o.text or "").strip()
                          for o in self.findElements(option_locator)))

    def _first_option_text(self, option_locator):
        """返回下拉里第一个非空选项文本（跳过'请选择'），无则返回空串"""
        for opt in self.findElements(option_locator):
            v = (opt.get_attribute("value") or "").strip()
            t = (opt.text or "").strip()
            if v and t:
                return t
        return ""

    def get_first_supplier_name(self):
        return self._first_option_text(self.SUPPLIER_OPTIONS)

    def get_first_warehouse_name(self):
        return self._first_option_text(self.WAREHOUSE_OPTIONS)

    # ================= 复合操作 =================
    def create_order(self, order_no=None, supplier=None, warehouse=None,
                     total_amount=100.5, currency=None,
                     order_time=None, order_status="待确认", remark=""):
        """
        完整新建一个采购单：供应商/仓库未指定时自动取第一个真实选项，
        订单编号未指定时自动生成唯一编号（时间戳）。
        currency 默认 None=保持表单默认 CNY，不操作下拉；
        需要换币种时传完整文本（如 "USD 美元"）。
        """
        order_no = order_no or ("PO" + str(int(_time.time() * 1000)))
        # 超时关单定时器（每 60s 扫描，15 分钟阈值）会把过期未支付订单置为已取消——
        # 造数时间必须用当前时刻，否则建单后秒级被取消，确认/状态断言全部失效
        if order_time is None:
            lt = _time.localtime()
            order_time = "%04d-%02d-%02dT%02d:%02d" % (lt.tm_year, lt.tm_mon, lt.tm_mday,
                                                       lt.tm_hour, lt.tm_min)
        self._wait_options_loaded(self.SUPPLIER_OPTIONS)
        self._wait_options_loaded(self.WAREHOUSE_OPTIONS)
        supplier = supplier or self.get_first_supplier_name()
        warehouse = warehouse or self.get_first_warehouse_name()
        assert supplier, "供应商下拉无可用选项（请确认 /supplier/list 有数据）"
        assert warehouse, "仓库下拉无可用选项（请确认 /warehouse/list 有数据）"

        self.input_order_no(order_no)
        self.select_supplier(supplier)
        self.select_warehouse(warehouse)
        self.input_amount(total_amount)
        if currency:
            self.select_currency(currency)
        self.input_order_time(order_time)
        self.select_status(order_status)
        self.input_remark(remark)
        self.click_save()
        return order_no

    def update_status_by_no(self, order_no, status_text):
        """按订单编号打开编辑弹窗，仅改状态后保存（校验状态流转）"""
        edit_btn = (By.XPATH,
                    "//tbody/tr[td[1]/strong[text()='%s']]/td[8]//button[@title='编辑']" % order_no)
        self.waitForElementClickable(edit_btn)
        self.driver.execute_script("arguments[0].click();", self.findElement(edit_btn))
        # JS 点击后 Vue nextTick 渲染弹窗，等弹窗内"保存"按钮出现再操作，
        # 否则状态下拉/保存按钮定位可能命中列表页元素（保存按钮为弹窗独有）
        self.waitForElementVisible(self.SAVE_BTN)
        self.select_status(status_text)
        self.click_save()

    def update_remark_by_no(self, order_no, remark):
        """按订单编号打开编辑弹窗，仅改备注后保存（编辑功能正向校验）"""
        edit_btn = (By.XPATH,
                    "//tbody/tr[td[1]/strong[text()='%s']]/td[8]//button[@title='编辑']" % order_no)
        self.waitForElementClickable(edit_btn)
        self.driver.execute_script("arguments[0].click();", self.findElement(edit_btn))
        self.waitForElementVisible(self.SAVE_BTN)
        self.input_remark(remark)
        self.click_save()

    def delete_order_by_no(self, order_no):
        """
        按订单编号删除。删除按钮与确认层按钮均用 JS 原生 click：
        自定义弹层上 Selenium 原生 click 偶发不触发事件。
        """
        # 等上一条 toast 消失，避免遮挡按钮
        self.waitForElementInvisible(self.TOAST_MSG)

        del_btn = (By.XPATH,
                   "//tbody/tr[td[1]/strong[text()='%s']]/td[8]//button[@title='删除']" % order_no)
        self.waitForElementClickable(del_btn)
        self.driver.execute_script("arguments[0].click();", self.findElement(del_btn))

        self.waitForElementClickable(self.CONFIRM_DELETE_OK)
        self.driver.execute_script("arguments[0].click();", self.findElement(self.CONFIRM_DELETE_OK))

    # ================= 表格断言 =================
    def get_last_row_order_no(self):
        """列表最后一行订单编号（新订单按主键序排在末尾）"""
        return self.findElement(self.LAST_ROW_ORDER_NO).text.strip()

    def get_status_by_no(self, order_no):
        """按订单号读该行状态（不依赖排序位置）。
        注意用 contains(.,) 而非 contains(text(),)：单号包在 td>strong 里，
        text() 只匹配 td 直接文本节点，永远不命中（曾导致断言假失败超时）。"""
        loc = (By.XPATH, "//tbody/tr[td[1][contains(.,'%s')]]/td[6]/span" % order_no)
        return self.findElement(loc).text.strip()

    def get_first_row_order_no(self):
        """列表首行订单编号（id desc 排序下 = 最新创建的订单）"""
        return self.findElement(self.FIRST_ROW_ORDER_NO).text.strip()

    def get_first_row_status(self):
        """列表首行状态（id desc 排序下 = 最新创建的订单）"""
        return self.findElement(self.FIRST_ROW_STATUS).text.strip()

    def get_last_row_status(self):
        return self.findElement(self.LAST_ROW_STATUS).text.strip()

    def get_row_status_texts(self):
        return [e.text.strip() for e in self.findElements(self.ROW_STATUS_TEXTS)]

    # ================= 提示读取 =================
    def get_toast(self, timeout=10):
        """轮询读取 toast：持续观察整个窗口期，返回最后一次观察到的文本。

        toast 是 JS 动态创建、2.5s 后自动移除，且操作前后可能多条并存
        （如“添加成功”未消失时触发“确认/修改”），首次命中即返回会
        抢读到上一步的残留提示，故采用与温度页一致的观察窗口模式。
        """
        end = _time.time() + timeout
        last = ""
        while _time.time() < end:
            try:
                t = self.findElement(self.TOAST_MSG).text.strip()
                if t:
                    last = t
            except Exception:
                pass
            _time.sleep(0.2)
        return last


if __name__ == "__main__":
    # 冒烟自检：直接打开页面验证定位器
    from tools import Tools
    from page.backend_login_page import BackendLoginPage

    lg = BackendLoginPage(Tools.get_driver())
    lg.open_url()
    lg.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    p = BackendPurchase(lg.driver)
    p.open_url()
    print("新建按钮存在:", p.isElementExist(p.NEW_ORDER_BTN))
    print("行数:", p.get_order_row_count())
    p.driver.quit()


# ================= RQ-04 A 服务端分页（2026-11-22） =================
PAGE_INFO = (By.XPATH, "//div[contains(.,'条 · 第') and contains(.,'页')]")
PREV_BTN = (By.XPATH, "//button[contains(.,'上一页')]")
NEXT_BTN = (By.XPATH, "//button[contains(.,'下一页')]")
SIZE_SELECT = (By.XPATH, "//select[option[contains(.,'条/页')]]")


def pagination_info(self):
    """读分页条文本，返回 (total, page, pages)"""
    import re
    txt = self.findElement(PAGE_INFO).text
    m = re.search(r"共\s*(\d+)\s*条.*?第\s*(\d+)\s*/\s*(\d+)\s*页", txt)
    assert m, "分页条文本解析失败: %r" % txt
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def click_next(self):
    from selenium.webdriver.support.ui import WebDriverWait
    _, before, _ = self.pagination_info()
    self.driver.execute_script("arguments[0].click();",
                               self.findElement(NEXT_BTN))
    WebDriverWait(self.driver, 10).until(
        lambda d: self.pagination_info()[1] == before + 1)


def click_prev(self):
    from selenium.webdriver.support.ui import WebDriverWait
    _, before, _ = self.pagination_info()
    self.driver.execute_script("arguments[0].click();",
                               self.findElement(PREV_BTN))
    WebDriverWait(self.driver, 10).until(
        lambda d: self.pagination_info()[1] == before - 1)


def change_page_size(self, size):
    """切换每页条数（JS 遍历找含目标 option 的 select → 赋值 + change）"""
    self.driver.execute_script(
        "var target=String(arguments[0]);"
        "var all=document.querySelectorAll('select');"
        "for(var i=0;i<all.length;i++){"
        "  if(all[i].querySelector(\"option[value='\"+target+\"']\")){"
        "    all[i].value=target;"
        "    all[i].dispatchEvent(new Event('change',{bubbles:true}));"
        "    return 'ok';"
        "  }"
        "}"
        "throw new Error('size select not found');", str(size))
    _time.sleep(1.2)


def is_next_disabled(self):
    return self.findElement(NEXT_BTN).get_attribute("disabled") is not None


def is_prev_disabled(self):
    return self.findElement(PREV_BTN).get_attribute("disabled") is not None


for _fn in (pagination_info, click_next, click_prev, change_page_size,
            is_next_disabled, is_prev_disabled):
    setattr(BackendPurchase, _fn.__name__, _fn)
