# -*- coding: utf-8 -*-
"""跨境通关管理页面 PO（列表 + 新增/编辑弹窗 + 状态流转 + 删除）"""
import time as _time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BackendCustoms(BasePage):
    """跨境通关管理页面（列表 + 新增/编辑通关弹窗）

    结构差异点（相对 task/purchase）：
    - 搜索/状态筛选走【后端接口】（点'查询'才 loadCustoms），不是前端 computed
    - 弹窗有 modal-overlay class（与 task 同款）
    - toast 是 div.toast > span（与 purchase 同款）
    - 弹窗内'口岸'是文本输入框；过滤栏的'口岸'才是下拉
    - 通关单号由后端自动生成（CN-时间戳）
    """

    URL = BASE_URL + "customs.html"

    # ================= 列表页元素 =================
    NEW_DECL_BTN = (By.XPATH, "//button[contains(normalize-space(.),'新增通关')]")
    SEARCH_INPUT = (By.XPATH, "//input[@placeholder='搜索订单号或报关单号...']")
    STATUS_FILTER = (By.XPATH, "//select[option[text()='全部状态']]")
    QUERY_BTN = (By.XPATH, "//button[contains(text(),'查询')]")
    RESET_BTN = (By.XPATH, "//button[contains(text(),'重置')]")
    # 数据行特征：第1列通关信息含货物名 h4；空状态行 colspan=7 无 h4
    CUSTOMS_ROWS = (By.XPATH, "//tbody/tr[td[1]//h4]")

    # ================= 新增/编辑弹窗元素 =================
    MODAL_TITLE = (By.XPATH, "//div[contains(@class,'modal-overlay')]//div[contains(text(),'新增通关')]")
    ORDER_NO_SELECT = (By.XPATH, "//label[contains(.,'订单号')]/following-sibling::select")
    CARGO_NAME_SELECT = (By.XPATH, "//label[contains(.,'货物名称')]/following-sibling::select")
    CARGO_NAME_OPTIONS = (By.XPATH, "//label[contains(.,'货物名称')]/following-sibling::select/option")
    ORIGIN_INPUT = (By.XPATH, "//label[contains(.,'原产国')]/following-sibling::input")
    PORT_INPUT = (By.XPATH, "//label[contains(.,'口岸')]/following-sibling::input")
    WEIGHT_INPUT = (By.XPATH, "//label[contains(.,'重量')]/following-sibling::input")
    VALUE_INPUT = (By.XPATH, "//label[contains(.,'货值')]/following-sibling::input")
    DECLARE_TIME_INPUT = (By.XPATH, "//label[contains(.,'申报时间')]/following-sibling::input")
    CUSTOMS_STATUS_SELECT = (By.XPATH, "//label[contains(.,'通关状态')]/following-sibling::select")
    REMARK_TEXTAREA = (By.XPATH, "//label[contains(.,'备注')]/following-sibling::textarea")
    SAVE_BTN = (By.XPATH, "//button[contains(text(),'保存')]")  # 弹窗打开时全页唯一
    CANCEL_BTN = (By.XPATH, "//button[contains(text(),'取消')]")

    # ================= Toast =================
    TOAST_MSG = (By.XPATH, "//div[contains(@class,'toast')]/span")

    # ================= 表格相关元素 =================
    # 注意：customs 列表按 create_time desc 排序，新记录在【第一行】，
    # 与 task/purchase 的主键序相反——故断言全部按订单号定位行，不依赖排序
    ROW_STATUS_TEXTS = (By.XPATH, "//tbody/tr/td[6]/span")

    # ================= 确认删除层 =================
    CONFIRM_DELETE_OK = (By.XPATH, "//button[contains(.,'确认删除')]")
    CONFIRM_DELETE_CANCEL = (By.XPATH, "//button[contains(text(),'取消')]")

    # ================= 列表页方法 =================
    def open_url(self):
        self.driver.get(self.URL)

    def click_new_decl(self):
        self.click(self.NEW_DECL_BTN)

    def search(self, keyword):
        """输入关键字后必须点查询（customs 搜索走后端接口）"""
        self.input(self.SEARCH_INPUT, keyword)
        self.click(self.QUERY_BTN)

    # ============ 文案别名（2026-11-21）：页面文案已改为 待报关/报关中/放行/报关受阻 ============
    # 脚本用例层沿用旧口径（待申报/已申报/已放行），在 page 层统一转换，用例零改动
    TEXT_TO_PAGE = {'待申报': '待报关', '已申报': '报关中', '查验中': '报关中',
                    '已放行': '放行', '放行': '放行', '报关受阻': '报关受阻'}
    PAGE_TO_TEXT = {'待报关': '待申报', '报关中': '已申报', '放行': '已放行', '报关受阻': '报关受阻'}

    @classmethod
    def _to_page_text(cls, text):
        return cls.TEXT_TO_PAGE.get(text, text)

    @classmethod
    def _from_page_text(cls, text):
        return cls.PAGE_TO_TEXT.get(text, text)

    def _select_dropdown_js(self, locator, page_text, retries=3):
        """Selenium Select 类原生操作偶发不触发 Vue v-model 更新（UI 回归 2026-11-21 实证）。
        策略：Selenium click option（真实鼠标事件链，最接近用户操作）为主，
        JS 设值+change 派发为兜底，两种方式读回校验+重试"""
        import time as _t
        from selenium.webdriver.common.by import By as _By
        last_err = None
        for _ in range(retries):
            el = self.findElement(locator)
            try:
                opt = el.find_element(
                    _By.XPATH, ".//option[normalize-space(text())='%s']" % page_text)
                self.click(opt)
            except Exception:
                # option 点击失败（遮挡/不可见）退回 JS 兜底
                ok = self.driver.execute_script(
                    "const el = arguments[0], t = arguments[1];"
                    "const opt = Array.from(el.options).find(o => o.text.trim() === t);"
                    "if (!opt) { return '无选项: ' + t; }"
                    "el.value = opt.value;"
                    "el.dispatchEvent(new Event('input', {bubbles: true}));"
                    "el.dispatchEvent(new Event('change', {bubbles: true}));"
                    "return el.value === opt.value ? 'ok' : '读回不一致';",
                    el, page_text)
                if ok != 'ok':
                    last_err = ok
                    _t.sleep(0.5)
                    continue
            _t.sleep(0.3)
            cur = el.get_attribute('value')
            expected = self.driver.execute_script(
                "const el = arguments[0], t = arguments[1];"
                "const opt = Array.from(el.options).find(o => o.text.trim() === t);"
                "return opt ? opt.value : null;", el, page_text)
            if cur == expected:
                return
            last_err = '点击后值未保持'
            _t.sleep(0.5)
        raise RuntimeError(f'下拉设值未生效（{retries} 次重试后仍 {last_err}）: {page_text}')

    def filter_status(self, status_text):
        """选择状态下拉后必须点查询（走后端接口）；脚本口径→页面文案→JS 设值"""
        self._select_dropdown_js(self.STATUS_FILTER, self._to_page_text(status_text))
        self.click(self.QUERY_BTN)

    def get_customs_row_count(self):
        return len(self.findElements(self.CUSTOMS_ROWS))

    # ================= 覆写 input：兼容 Vue 双向绑定 =================
    def input(self, locator, value):
        """number/datetime-local 用 JS 设值 + 派发 input/change（与 task/purchase 同一套）"""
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
    def select_order_no(self, order_no):
        self.select_dropdown(self.ORDER_NO_SELECT, order_no)

    def select_cargo_name(self, cargo_name):
        self.select_dropdown(self.CARGO_NAME_SELECT, cargo_name)

    def input_origin(self, origin):
        self.input(self.ORIGIN_INPUT, origin)

    def input_port(self, port):
        self.input(self.PORT_INPUT, port)

    def input_weight(self, weight):
        self.input(self.WEIGHT_INPUT, weight)

    def input_value(self, value):
        self.input(self.VALUE_INPUT, value)

    def input_declare_time(self, declare_time):
        self.input(self.DECLARE_TIME_INPUT, declare_time)

    def select_customs_status(self, status_text):
        self._select_dropdown_js(self.CUSTOMS_STATUS_SELECT, self._to_page_text(status_text))

    def input_remark(self, remark):
        self.input(self.REMARK_TEXTAREA, remark)

    def click_save(self):
        self.click(self.SAVE_BTN)

    def click_cancel(self):
        self.click(self.CANCEL_BTN)

    def is_modal_open(self):
        return self.isElementExist(self.MODAL_TITLE)

    # ================= 下拉真实选项 =================
    def _first_option_text(self, option_locator):
        for opt in self.findElements(option_locator):
            v = (opt.get_attribute("value") or "").strip()
            t = (opt.text or "").strip()
            if v and t:
                return t
        return ""

    def get_first_cargo_name(self):
        return self._first_option_text(self.CARGO_NAME_OPTIONS)

    # ================= 复合操作 =================
    def create_declaration(self, order_no, cargo_name=None, origin="泰国", port="磨憨口岸",
                           weight=12.5, value=20.0, declare_time="2026-10-13T09:00",
                           customs_status="待申报", remark=""):
        """
        完整新增一条通关记录：订单号必传（来自采购单链路），
        货物名称未指定时取第一个真实货物 option。
        """
        cargo_name = cargo_name or self.get_first_cargo_name()
        assert cargo_name, "货物下拉无可用选项（请确认 /goods/list 有数据）"

        self.select_order_no(order_no)
        self.select_cargo_name(cargo_name)
        self.input_origin(origin)
        self.input_port(port)
        self.input_weight(weight)
        self.input_value(value)
        self.input_declare_time(declare_time)
        self.select_customs_status(customs_status)
        self.input_remark(remark)
        self.click_save()

    def update_status_by_order_no(self, order_no, status_text, decl_no=None):
        """按订单号打开编辑弹窗，改通关状态后保存。
        decl_no 提供时按报关单号（td[3]）精确定位——同订单号多单场景
        （共享 SEED_ORDER_NO）下 order_no 定位会撞残留行，必须用 decl_no 隔离"""
        if decl_no:
            edit_btn = (By.XPATH,
                        "//tbody/tr[td[3][normalize-space(.)='%s']]/td[7]//button[@title='编辑']"
                        % decl_no)
        else:
            edit_btn = (By.XPATH,
                        "//tbody/tr[td[2][normalize-space(.)='%s']]/td[7]//button[@title='编辑']"
                        % order_no)
        self.waitForElementClickable(edit_btn)
        self.driver.execute_script("arguments[0].click();", self.findElement(edit_btn))
        self.select_customs_status(status_text)
        self.click_save()

    def is_row_exists(self, order_no):
        """按订单号判断行是否还在列表（删除验证用）"""
        loc = (By.XPATH, "//tbody/tr[td[2][normalize-space(.)='%s']]" % order_no)
        return self.isElementExist(loc)

    def delete_by_order_no(self, order_no, retries=3):
        """按订单号删除通关记录（JS 原生 click + 等旧 toast 消失）。
        2026-11-21 UI 回归实证：确认层 JS click 偶发不触发 Vue executeDelete
        （渲染竞态），加「删后验证行消失，未消失重定位重试」防抖"""
        import time as _t
        for _ in range(retries):
            self.waitForElementInvisible(self.TOAST_MSG)
            del_btn = (By.XPATH,
                       "//tbody/tr[td[2][normalize-space(.)='%s']]/td[7]//button[@title='删除']" % order_no)
            self.waitForElementClickable(del_btn)
            self.driver.execute_script("arguments[0].click();", self.findElement(del_btn))

            self.waitForElementClickable(self.CONFIRM_DELETE_OK)
            self.driver.execute_script("arguments[0].click();", self.findElement(self.CONFIRM_DELETE_OK))

            # toast 短暂（2~3s），先抓再等列表刷新验证
            _t.sleep(1)
            toast = self.get_toast(timeout=3) or ''
            _t.sleep(1.5)
            if not self.is_row_exists(order_no):
                return toast
        raise RuntimeError(f'通关记录删除未生效（{retries} 次重试后行仍在列表）: {order_no}')

    # ================= 表格断言（按订单号定位行，不依赖列表排序） =================
    def get_decl_no_by_order_no(self, order_no):
        """按订单号取报关单号（第3列）"""
        loc = (By.XPATH,
               "//tbody/tr[td[2][normalize-space(.)='%s']]/td[3]" % order_no)
        return self.findElement(loc).text.strip()

    def get_status_by_order_no(self, order_no):
        """按订单号取通关状态（第6列），页面文案反向映射回脚本口径"""
        loc = (By.XPATH,
               "//tbody/tr[td[2][normalize-space(.)='%s']]/td[6]/span" % order_no)
        return self._from_page_text(self.findElement(loc).text.strip())

    def get_row_status_texts(self):
        return [self._from_page_text(e.text.strip())
                for e in self.findElements(self.ROW_STATUS_TEXTS)]

    # ================= 提示读取 =================
    def get_toast(self, timeout=10):
        """轮询读取 toast：持续观察整个窗口期，返回最后一次观察到的文本。

        toast 由 JS 动态创建、2.5s 后自动移除，操作前后可能多条并存
        （"新增通关"的「添加成功」未消失时触发「编辑→保存」，首次命中即
        返回会抢读到上一步的残留提示）。2026-11-22 全量回归 test_04
        三跳链路即因此误判为「修改通关状态失败」，故与采购页统一改为
        观察窗口模式（取窗口内最后一次观察值 = 最新一条提示）。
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
