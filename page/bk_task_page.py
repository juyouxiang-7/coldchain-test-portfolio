from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BackendTask(BasePage):
    """运输任务管理页面（列表 + 新建任务弹窗）"""

    URL = BASE_URL + "task.html"

    # ================= 列表页元素 =================
    NEW_TASK_BTN = (By.XPATH, "//button[contains(normalize-space(.),'新建任务')]")
    SEARCH_INPUT = (By.XPATH, "//input[@placeholder='搜索任务编号、司机或路线...']")
    STATUS_FILTER = (By.XPATH, "//select[option[text()='全部状态']]")
    QUERY_BTN = (By.XPATH, "//button[contains(text(),'查询')]")
    RESET_BTN = (By.XPATH, "//button[contains(text(),'重置')]")
    TASK_ROWS = (By.XPATH, "//tbody/tr[td[1]/strong]")

    # ================= 新建任务弹窗元素 =================
    MODAL_TITLE = (By.XPATH, "//div[contains(@class,'modal-overlay')]//div[contains(text(),'新建任务')]")
    ORDER_NO_SELECT = (By.XPATH, "//label[text()='订单号']/following-sibling::select")
    CARGO_TYPE_SELECT = (By.XPATH, "//label[contains(.,'货物类型')]/following-sibling::select")
    REQUIRE_TEMP_INPUT = (By.XPATH, "//label[contains(.,'要求温度')]/following-sibling::input")
    PLAN_START_INPUT = (By.XPATH, "//label[contains(.,'计划开始时间')]/following-sibling::input")
    PLAN_END_INPUT = (By.XPATH, "//label[contains(.,'计划结束时间')]/following-sibling::input")
    TASK_STATUS_SELECT = (By.XPATH, "//label[text()='任务状态']/following-sibling::select")
    REMARK_TEXTAREA = (By.XPATH, "//label[text()='备注']/following-sibling::textarea")
    # 分配字段（BUG-01 修复后新增：路线/车辆/司机必填，入境段选填）
    ROUTE_SELECT = (By.XPATH, "//label[contains(.,'运输路线')]/following-sibling::select")
    VEHICLE_SELECT = (By.XPATH, "//label[contains(.,'运输车辆')]/following-sibling::select")
    DRIVER_SELECT = (By.XPATH, "//label[contains(.,'境外司机')]/following-sibling::select")
    CUSTOMS_DRIVER_SELECT = (By.XPATH, "//label[contains(.,'入境中国司机')]/following-sibling::select")
    CUSTOMS_VEHICLE_SELECT = (By.XPATH, "//label[contains(.,'入境中国车辆')]/following-sibling::select")
    SAVE_BTN = (By.XPATH, "//button[contains(text(),'保存')]")
    CANCEL_BTN = (By.XPATH, "//button[contains(text(),'取消')]")
    TOAST_MSG = (By.XPATH, "//span[contains(@class,'toast-message')]")

    # ================= 表格相关元素 =================
    LAST_ROW_TASK_NO = (By.XPATH, "//tbody/tr[last()]/td[1]/strong")
    ROW_STATUS_TEXTS = (By.XPATH, "//tbody/tr/td[6]/span")
    CONFIRM_DELETE_BTN = (By.ID, "confirmDelete")
    CANCEL_DELETE_BTN = (By.ID, "cancelDelete")

    # ================= 列表页方法 =================
    def open_url(self):
        self.driver.get(self.URL)

    def click_new_task(self):
        self.click(self.NEW_TASK_BTN)

    def search(self, keyword):
        self.input(self.SEARCH_INPUT, keyword)
        self.click(self.QUERY_BTN)

    def filter_status(self, status_text):
        self.select_dropdown(self.STATUS_FILTER, status_text)
        self.click(self.QUERY_BTN)

    def reset(self):
        self.click(self.RESET_BTN)

    def get_task_row_count(self):
        return len(self.findElements(self.TASK_ROWS))

    # ================= 覆写 input：兼容 Vue 双向绑定 =================
    def input(self, locator, value):
        """
        Selenium 原生 send_keys 在部分浏览器/驱动下对 number、datetime-local 类型
        不会触发 Vue 的 v-model 同步，导致提交时后端收不到值。
        这里用 JS 设值 + 派发 input/change 事件；其它类型仍走原生，保留真实交互。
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
    def select_order_no(self, order_no):
        self.select_dropdown(self.ORDER_NO_SELECT, order_no)

    def select_cargo_type(self, cargo_type):
        self.select_dropdown(self.CARGO_TYPE_SELECT, cargo_type)

    def input_require_temp(self, require_temp):
        self.input(self.REQUIRE_TEMP_INPUT, require_temp)

    def input_plan_start(self, plan_start):
        self.input(self.PLAN_START_INPUT, plan_start)

    def input_plan_end(self, plan_end):
        self.input(self.PLAN_END_INPUT, plan_end)

    def select_task_status(self, task_status):
        self.select_dropdown(self.TASK_STATUS_SELECT, task_status)

    def input_remark(self, remark):
        self.input(self.REMARK_TEXTAREA, remark)

    def _select_first_option(self, locator):
        """选下拉的第一个数据项（跳过占位的"请选择"，用 JS 保证 Vue v-model 同步）"""
        el = self.waitForElementVisible(locator)
        self.driver.execute_script(
            "const el=arguments[0]; if(el.options.length>1){el.selectedIndex=1;"
            "el.dispatchEvent(new Event('change',{bubbles:true}));}",
            el)

    def select_route(self):
        self._select_first_option(self.ROUTE_SELECT)

    def select_vehicle(self):
        self._select_first_option(self.VEHICLE_SELECT)

    def select_driver(self):
        self._select_first_option(self.DRIVER_SELECT)

    def select_customs_driver(self):
        self._select_first_option(self.CUSTOMS_DRIVER_SELECT)

    def select_customs_vehicle(self):
        self._select_first_option(self.CUSTOMS_VEHICLE_SELECT)

    def click_save(self):
        self.click(self.SAVE_BTN)

    def click_cancel(self):
        self.click(self.CANCEL_BTN)

    def is_modal_open(self):
        return self.isElementExist(self.MODAL_TITLE)

    def create_task(self, order_no=None, cargo_type="金枕头榴莲", require_temp=-18.0,
                    plan_start="2026-10-11T08:00", plan_end="2026-10-11T20:00",
                    task_status="待出发", remark="", with_assign=True):
        """完整新建一个任务：填写弹窗并保存。
        with_assign=True 时选齐路线/车辆/境外司机（BUG-01 修复后必填）；
        False 时不选，用于验证必填校验提示。"""
        if order_no:
            self.select_order_no(order_no)
        if with_assign:
            self.select_route()
            self.select_vehicle()
            self.select_driver()
        self.select_cargo_type(cargo_type)
        self.input_require_temp(require_temp)
        self.input_plan_start(plan_start)
        self.input_plan_end(plan_end)
        self.select_task_status(task_status)
        self.input_remark(remark)
        self.click_save()

    # ================= 表格断言与数据清理 =================
    def get_last_row_task_no(self):
        """列表最后一行任务编号（假设新任务排在末尾）"""
        return self.findElement(self.LAST_ROW_TASK_NO).text.strip()

    def get_row_status_texts(self):
        return [e.text.strip() for e in self.findElements(self.ROW_STATUS_TEXTS)]

    def delete_task_by_no(self, task_no):
        """
        按任务编号删除。两处用 JS 原生 click：
        1) 页面自定义确认层的按钮，Selenium 原生 click 偶发不触发事件；
        2) 按钮被 toast 遮挡时原生 click 报 element not interactable。
        """
        # 等上一条 toast 消失，避免被遮挡
        self.waitForElementInvisible(self.TOAST_MSG)

        del_btn = (By.XPATH,
                   "//tbody/tr[td[1]/strong[text()='%s']]/td[8]//button[@title='删除']" % task_no)
        # 等按钮可点击后再 JS 点击（双保险）
        self.waitForElementClickable(del_btn)
        self.driver.execute_script("arguments[0].click();", self.findElement(del_btn))

        self.waitForElementClickable(self.CONFIRM_DELETE_BTN)
        self.driver.execute_script("arguments[0].click();",
                                   self.findElement(self.CONFIRM_DELETE_BTN))

    # ================= 提示读取 =================
    def get_toast(self, timeout=10):
        """
        读取系统提示文案：轮询直到文本非空
        （toast 出现有渲染时序，直接读会偶发空字符串）
        """
        import time as _time
        end = _time.time() + timeout
        while _time.time() < end:
            try:
                t = self.findElement(self.TOAST_MSG).text.strip()
                if t:
                    return t
            except Exception:
                pass
            _time.sleep(0.2)
        return ""