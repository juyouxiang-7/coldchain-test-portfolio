# -*- coding: utf-8 -*-
"""温控监控页面 PO（矩阵布局 + 录入弹窗 + 详情/删除 + 原生 confirm）"""
import time as _time

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select

from base.base_page import BasePage
from config import BASE_URL


class BackendTemperature(BasePage):
    """冷链温湿度矩阵监控页面

    与 task/purchase/customs 完全不同（原生 JS + fetch，非 Vue）：
    - 主区域是矩阵而非表格：按任务分组 section，行=车辆、列=站点
    - 录入弹窗控件全部按 id 定位（#addModal）
    - toast 是 JS 动态创建的 body 直属 div（无 class），用 style 特征定位
    - 删除走 详情弹窗 -> 原生 confirm（window.confirm）
    """

    URL = BASE_URL + "temperature.html"

    # ================= 录入弹窗（原生 JS，按 id） =================
    OPEN_ADD_MODAL_BTN = (By.XPATH, "//button[contains(.,'录入温湿度')]")
    ADD_MODAL = (By.ID, "addModal")
    ADD_TASK_SELECT = (By.ID, "addTaskSelect")
    ADD_VEHICLE_SELECT = (By.ID, "addVehiclePlate")
    ADD_NODE_SELECT = (By.ID, "addNode")
    ADD_TEMP_INPUT = (By.ID, "addCurrentTemp")
    ADD_HUMIDITY_INPUT = (By.ID, "addCurrentHumidity")
    ADD_REMARK_INPUT = (By.ID, "addRemark")
    SUBMIT_BTN = (By.XPATH, "//button[contains(.,'确认录入')]")
    CANCEL_BTN = (By.XPATH, "//button[contains(.,'取消')]")

    # ================= Toast（JS 动态创建：fixed top/right 的 body 直属 div） =================
    TOAST_MSG = (By.XPATH, "//body/div[contains(@style,'top')][contains(@style,'right')]")

    # ================= 列表页方法 =================
    def open_url(self):
        self.driver.get(self.URL)

    def input_filter_task_no(self, task_no):
        """任务编号筛选（oninput 实时过滤矩阵，异常分析弹窗同样按此过滤）"""
        self.input((By.ID, "filterTaskNo"), task_no)

    def click_open_add_modal(self):
        self.click(self.OPEN_ADD_MODAL_BTN)

    def is_modal_open(self):
        # 弹窗 display:none 时不可见 -> findElement 超时返回 False；flex 时可见 -> True
        return self.isElementExist(self.ADD_MODAL)

    # ================= 异常观测面 =================
    # 统计卡片（顶部）：异常记录数
    STAT_ABNORMAL = (By.ID, "statAbnormal")

    # 异常分析弹窗（点击"异常记录"统计卡片打开）
    ABNORMAL_MODAL = (By.ID, "abnormalModal")
    MINI_STAT_TMPL = "//div[contains(@class,'mini-stat-card %s')]/div[contains(@class,'mini-stat-value')]"
    # 补救建议分类（🔥 温度偏高 / ❄️ 温度偏低 / 💧 湿度过高 / 🏜️ 湿度过低 / 🚨 综合建议）
    REMEDY_CATEGORY_TMPL = "//div[contains(@class,'analysis-section')]//*[contains(.,'%s')]"

    # 详情弹窗（点矩阵单元格打开，viewRecord 动态创建）：状态 badge
    DETAIL_BADGE = (By.XPATH, "//div[contains(@class,'detail-modal-overlay')]//span[contains(@class,'badge')]")
    DETAIL_EDIT_TEMP = (By.ID, "editCurrentTemp")
    DETAIL_SAVE_BTN = (By.XPATH, "//button[contains(.,'保存修改')]")

    def get_stat_abnormal(self):
        """读取顶部'异常记录'统计数值"""
        el = self.findElement(self.STAT_ABNORMAL)
        return int((el.text or "0").strip() or 0)

    def set_stat_range(self, days):
        """RQ-06② 设置统计时间范围：''=全部 / 1=今日 / 7 / 30（JS 赋值 + change 触发重渲染）"""
        self.driver.execute_script(
            "var el=document.getElementById('statRange');"
            "el.value=arguments[0];"
            "el.dispatchEvent(new Event('change',{bubbles:true}));", str(days))
        _time.sleep(0.8)

    def get_stat_normal(self):
        """读取顶部'正常记录'统计数值（P4 N1 统计对账用）"""
        el = self.findElement((By.ID, "statNormal"))
        return int((el.text or "0").strip() or 0)

    def click_abnormal_analysis(self):
        """点击'异常记录'统计卡片打开异常分析弹窗"""
        self.click((By.XPATH, "//div[contains(@class,'stat-card')][.//*[@id='statAbnormal']]"))

    def is_abnormal_modal_open(self):
        return self.isElementExist(self.ABNORMAL_MODAL)

    def get_mini_stat(self, card_cls):
        """读取异常分析弹窗分类统计（temp/humidity/both）"""
        el = self.findElement((By.XPATH, self.MINI_STAT_TMPL % card_cls))
        return int((el.text or "0").strip() or 0)

    def is_remedy_category_exist(self, category):
        """断言补救建议分类存在（如 '温度偏高' / '温度偏低' / '湿度过高' / '湿度过低' / '综合建议'）"""
        return self.isElementExist((By.XPATH, self.REMEDY_CATEGORY_TMPL % category))

    # ================= 详情弹窗（viewRecord） =================
    def open_detail_by_temp(self, task_no, temp):
        """点击矩阵内显示该温度值的单元格，打开详情弹窗。

        单元格只显示 温度°C + 湿度%，不含站点名文本，因此按温度值定位
        （任务矩阵内每条记录温度唯一）。温度渲染格式为 toFixed(1)，如 -10.0°C。
        """
        cell = (By.XPATH,
                "//div[contains(@class,'task-section-header')][contains(.,'%s')]"
                "/following-sibling::div[contains(@class,'matrix-container')]"
                "//td[contains(@class,'cell-')][contains(.,'%.1f°C')]" % (task_no, temp))
        self.waitForElementClickable(cell)
        self.driver.execute_script("arguments[0].click();", self.findElement(cell))

    def get_detail_badge(self):
        """详情弹窗状态：'✅ 正常' / '⚠️ 异常'"""
        return self.findElement(self.DETAIL_BADGE).text.strip()

    def edit_temp_and_save(self, temp):
        """详情弹窗修改温度并保存（后端重算状态，矩阵刷新）"""
        self.input(self.DETAIL_EDIT_TEMP, temp)
        self.click(self.DETAIL_SAVE_BTN)

    # ================= 录入弹窗操作 =================
    def select_task_by_no(self, task_no, cargo_type):
        """任务下拉选项文本格式：{taskNo} — {cargoType}（value 是任务主键 id，这里按文本选）"""
        Select(self.findElement(self.ADD_TASK_SELECT)).select_by_visible_text(
            "%s — %s" % (task_no, cargo_type))

    def wait_vehicle_auto_filled(self, timeout=8):
        """车辆字段（BUG-34 修复后为只读 input）由任务联动自动带出：等值非空即可，
        无需也无法手动选择。任务未绑定车辆时此处超时失败。"""
        from selenium.webdriver.support.ui import WebDriverWait
        WebDriverWait(self.driver, timeout).until(
            lambda d: (self.findElement(self.ADD_VEHICLE_SELECT).get_attribute("value") or "").strip() != "")

    def select_first_vehicle(self):
        """兼容历史命名：BUG-34 修复后车辆随任务自动带出，仅等待带出完成"""
        self.wait_vehicle_auto_filled()

    def select_first_node(self):
        """站点下拉由任务路线联动填充：跳过'请选择站点'，选第一个站点"""
        self._select_node_by_index(1)

    def select_node_by_name(self, node_name):
        """按站点名精确选择（option 文本格式：{nodeName} ({location})）"""
        sel = Select(self.findElement(self.ADD_NODE_SELECT))
        for o in sel.options:
            txt = (o.text or "").strip()
            if txt.startswith(node_name):
                sel.select_by_visible_text(txt)
                return
        raise AssertionError("站点下拉无选项: %s" % node_name)

    def _select_node_by_index(self, index):
        sel = Select(self.findElement(self.ADD_NODE_SELECT))
        sel.select_by_index(index)

    def input_temp(self, temp):
        self.input(self.ADD_TEMP_INPUT, temp)

    def input_humidity(self, humidity):
        self.input(self.ADD_HUMIDITY_INPUT, humidity)

    def input_remark(self, remark):
        self.input(self.ADD_REMARK_INPUT, remark)

    def click_submit(self):
        self.click(self.SUBMIT_BTN)

    def click_cancel(self):
        self.click(self.CANCEL_BTN)

    # ================= 复合操作 =================
    def create_record(self, task_no, cargo_type, temp, humidity, remark=""):
        """录入一条温湿度记录（任务、车辆、站点联动选择第一个真实选项）"""
        self.select_task_by_no(task_no, cargo_type)
        self.select_first_vehicle()
        self.select_first_node()
        self.input_temp(temp)
        self.input_humidity(humidity)
        self.input_remark(remark)
        self.click_submit()

    def create_record_at(self, task_no, cargo_type, node_name, temp, humidity, remark=""):
        """录入一条温湿度记录到指定站点（用于异常矩阵用例：同车不同站点互不冲突）"""
        self.select_task_by_no(task_no, cargo_type)
        self.select_first_vehicle()
        self.select_node_by_name(node_name)
        self.input_temp(temp)
        self.input_humidity(humidity)
        self.input_remark(remark)
        self.click_submit()

    # ================= 矩阵断言 =================
    def _task_section(self, task_no):
        return (By.XPATH,
                "//div[contains(@class,'task-section-header')][contains(.,'%s')]" % task_no)

    def is_task_section_exist(self, task_no):
        return self.isElementExist(self._task_section(task_no))

    def get_cell_count(self, task_no, cell_cls):
        """统计某任务矩阵内指定类型单元格数（cell-normal / cell-abnormal）"""
        loc = (By.XPATH,
               "//div[contains(@class,'task-section-header')][contains(.,'%s')]"
               "/following-sibling::div[contains(@class,'matrix-container')]"
               "//td[contains(@class,'%s')]" % (task_no, cell_cls))
        return len(self.findElements(loc))

    # ================= 删除记录（详情弹窗 + 原生 confirm） =================
    def delete_first_record(self, task_no):
        """点击任务矩阵第一个有值单元格 -> 详情弹窗 -> 删除 -> 接受原生 confirm"""
        cell = (By.XPATH,
                "//div[contains(@class,'task-section-header')][contains(.,'%s')]"
                "/following-sibling::div[contains(@class,'matrix-container')]"
                "//td[contains(@class,'cell-')]" % task_no)
        self.waitForElementClickable(cell)
        self.driver.execute_script("arguments[0].click();", self.findElement(cell))
        self._delete_in_detail()

    def delete_record_at(self, task_no, temp):
        """按温度值定位并删除记录（异常用例各自清理自己的记录）"""
        self.open_detail_by_temp(task_no, temp)
        self._delete_in_detail()

    def _delete_in_detail(self):
        del_btn = (By.XPATH, "//button[contains(.,'删除')]")  # 详情弹窗内唯一删除按钮
        self.waitForElementClickable(del_btn)
        self.driver.execute_script("arguments[0].click();", self.findElement(del_btn))
        # BUG-35 修复后为自定义确认弹窗（原生 confirm 会被浏览器"阻止更多对话框"静默吞掉），
        # 点「确认执行」而非 accept_alert
        confirm_btn = (By.XPATH, "//button[contains(.,'确认执行')]")
        self.waitForElementClickable(confirm_btn)
        self.driver.execute_script("arguments[0].click();", self.findElement(confirm_btn))

    # ================= 提示读取 =================
    def get_toast(self, timeout=10):
        """轮询读取 toast。

        本页 toast 为 JS 动态创建、2.5s 后自动移除，且可多条并存
        （如选任务时提示湿度标准，提交后又提示录入成功）。
        因此持续观察整个窗口期，返回最后一次观察到的文本，
        避免拿到操作前的残留提示。
        """
        end = _time.time() + timeout
        last = ""
        while _time.time() < end:
            try:
                for el in reversed(self.findElements(self.TOAST_MSG)):
                    t = (el.text or "").strip()
                    if t:
                        last = t  # DOM 顺序靠后 = 最新创建
                        break
            except Exception:
                pass
            _time.sleep(0.2)
        return last
