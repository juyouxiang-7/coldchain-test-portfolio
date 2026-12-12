# -*- coding: utf-8 -*-
"""H5 司机工作台 PO（m/driver.html：任务筛选/详情弹层/出发到达/温湿度上报/消息中心）

已知交互限制：
  1. 越界温度二次确认走【页面内确认弹层】（#ca-ok/#ca-no），不是原生 confirm
  2. 详情弹层是底部抽屉（fixed bottom-sheet），操作按钮可能被视口裁剪 → JS 点击兜底
  3. 上报后弹层不关闭，仅清空温度输入
"""
import time

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from base.base_page import BasePage
from config import BASE_URL, EXPLICIT_WAIT
from tools import Tools

TASK_STATUS = ["待出发", "运输中", "已完成", "已取消"]


class MDriverPage(BasePage):
    URL = BASE_URL + "m/driver.html"

    # 状态筛选
    FILTER_ALL = (By.XPATH, "//div[@class='card']//button[contains(.,'全部')]")
    FILTER_WAIT = (By.XPATH, "//div[@class='card']//button[contains(.,'待出发')]")
    FILTER_DOING = (By.XPATH, "//div[@class='card']//button[contains(.,'运输中')]")
    FILTER_DONE = (By.XPATH, "//div[@class='card']//button[contains(.,'已完成')]")
    # 任务卡片（taskNo 用 monospace 样式）
    TASK_CARDS = (By.XPATH, "//div[@class='card'][.//span[contains(@style,'monospace')]]")
    # 详情弹层（底部抽屉）：以圆角上边特征定位根节点（CSSOM 会把 font-weight:600
    # 规范化为 font-weight: 600，标题/tag 结构也不稳定，抽屉根最可靠）
    DETAIL_SHEET = (By.XPATH, "//div[contains(@style,'border-radius:14px 14px')] | "
                              "//div[contains(@style,'border-radius: 14px 14px')]")
    DETAIL_CLOSE = (By.XPATH, "//button[contains(.,'关闭')]")
    DEPART_BTN = (By.XPATH, "//button[contains(.,'确认出发')]")
    ARRIVE_BTN = (By.XPATH, "//button[contains(.,'确认到达')]")
    # 温控上报表单
    STATION_SELECT = (By.XPATH, "//label[contains(.,'当前站点')]/following-sibling::select")
    TEMP_INPUT = (By.XPATH, "//label[contains(.,'当前温度')]/following-sibling::input")
    HUMIDITY_INPUT = (By.XPATH, "//label[contains(.,'当前湿度')]/following-sibling::input")
    REPORT_BTN = (By.XPATH, "//button[contains(.,'上报温度')]")
    OUT_WARN = (By.XPATH, "//div[contains(.,'该温度越界')]")
    # 页面内确认弹层（H5-01）
    CONFIRM_OK = (By.ID, "ca-ok")
    CONFIRM_NO = (By.ID, "ca-no")
    # 消息中心
    # CSSOM 规范化：cursor:pointer → cursor: pointer（带空格），不能带冒号匹配
    MSG_BELL = (By.XPATH, "//span[contains(@style,'cursor') and contains(.,'🔔')]")
    # 红点数字是铃铛 span 的唯一子 span（background:#f44336 会被规范化为 rgb(...)，不能按颜色匹配）
    MSG_BADGE = (By.XPATH, "//span[contains(@style,'cursor') and contains(.,'🔔')]/span")
    MSG_PANEL = (By.XPATH, "//div[contains(text(),'消息中心')]")
    TOAST = (By.XPATH, "//div[@class='toast']")

    def open_url(self):
        self.driver.get(self.URL)
        self.wait_app_ready()

    def wait_app_ready(self):
        """等 Vue 挂载完成 + 首屏任务列表请求返回。

        为什么必须等（2026-12-11 云端夜间回归 c1/c3~c9 共 9 条失败的怀疑根因）：
          1) 筛选栏按钮和任务卡片都是**静态 HTML**，Vue mount 之前就在 DOM 里
             可见、可点击，此时 click 不会触发 @click（handler 尚未绑定）→ 静默无效。
             Selenium 的 element_to_be_clickable 只判可见+enabled，拦不住这种情况。
          2) loadTasks() 是异步请求，列表为空时点筛选/点卡片都会落到错误状态
             （筛选看起来没生效、详情弹层等不到）。
        本地机器快、时序窗口窄所以一直没暴露；云端 runner 上稳定复现。
        """
        self.wait.until(lambda d: d.execute_script(
            "var el=document.querySelector('#app'); return !!(el && el.__vue_app__)"))
        self.wait.until(lambda d: d.execute_script(
            "return document.querySelectorAll(\"div.card span[style*='monospace']\").length>0"
            " || !!document.querySelector('.empty')"))

    # ===== 任务列表 =====
    def filter(self, status_text):
        locator = {"全部": self.FILTER_ALL, "待出发": self.FILTER_WAIT,
                   "运输中": self.FILTER_DOING, "已完成": self.FILTER_DONE}[status_text]
        # 校验筛选真的生效：等所有可见卡片的状态标签都属于目标状态。
        # 原来只 sleep(0.4) 就读列表，点击静默无效时会把「全量列表」当成筛选结果
        # （c1 就是这么红的：断言「运输中任务不该出现在待出发列表」失败）。
        # 2026-12-12 第三轮定位：「全部」原本在这里直接 click + sleep(0.2) 就返回，
        # 完全绕过了下面新加的「按钮态校验 + JS click 兜底」，成了唯一没被修到的分支。
        # 云端 c1 就死在这一步（ui-nightly-27 的 faildom 快照为证）：
        #   tab class = 全部/待出发/运输中 全带 plain，只有「已完成」是实心
        #   → filter 变量还停在 2，「全部」的点击根本没落地
        #   紧接着 task_nos() 读的是「已完成」视图的残留列表 → 断言失败
        # 前 5 个断言（待出发/运输中/已完成 三段筛选）全部通过，只有这最后一步挂。
        # 所以删掉这个早退分支，让「全部」走与其它三态完全相同的点击逻辑。

        # 2026-12-12 第二轮修复：云端 c1 连续 5 轮红，根因不是「等待条件写错」，
        # 而是**点击本身没送到 Vue**——胎打印证（ui-nightly-22 的 faildom）：
        #   07:43:55.167 点击元素 待出发（原生 click 未抛异常）
        #   07:44:05.786 超时截图：四个按钮里「全部」仍是实心，「待出发」仍带 plain
        #   期间服务端零请求 → 页面没刷新、filter 也没被重置，就是 click 没触发 @click
        # 本地用「430 视口 + CPU 降速 6 倍」三种条件都复现不出来，elementFromPoint
        # 命中的也确实是按钮本身，所以不再猜「为什么落空」，改为：**点完必须验证状态真的切了**。
        # 判据落在按钮 class 上（:class="filter===0 ? '' : 'plain'"）——它直接反映 filter 变量，
        # 比从列表内容反推可靠，也不会被「全量列表恰好都匹配」骗过。
        def _applied(d):
            for text, loc in (("全部", self.FILTER_ALL), ("待出发", self.FILTER_WAIT),
                              ("运输中", self.FILTER_DOING), ("已完成", self.FILTER_DONE)):
                cls = d.find_element(*loc).get_attribute("class") or ""
                is_active = "plain" not in cls
                if is_active != (text == status_text):
                    return False
            return True

        last = None
        for attempt, how in ((1, "原生 click"), (2, "JS click")):
            btn = self.waitForElementClickable(locator)
            if attempt == 1:
                btn.click()
            else:
                # 元素级点击：完全绕过坐标计算和遮挡判断，直接派发到目标节点。
                # 原生 click 落空且不抛异常的唯一解释就是「事件没打到这个节点」，
                # 这一招正好绕过那个不确知的原因。
                self.driver.execute_script("arguments[0].click();", btn)
            try:
                WebDriverWait(self.driver, 2).until(_applied)
                if attempt == 2:
                    Tools.log(f"筛选「{status_text}」原生点击未生效，改用 JS click 后生效")
                break
            except TimeoutException as e:
                last = e
                if attempt == 2:
                    # 两种点法都没让 filter 变量改变：把现场全打进异常信息，
                    # 随 ui.log 一起上传，下一轮不用再靠截图猜。
                    raise AssertionError(
                        f"筛选「{status_text}」点击未生效（原生 click + JS click 均无效果）。"
                        f"现场：{self._filter_diag(status_text)}") from e

        # 列表内容复核：filter 变量切了，还要确认列表真的按它重渲染了。
        # 注意 all([]) 恒为 True——Vue 切换筛选会先清空再重渲染，空窗口里
        # find_elements 返回 [] 会立刻放行，随后 task_nos() 拿到空列表。
        # 所以显式要求「至少一张卡片且全部符合目标状态」，空态占位同样放行。
        if status_text == "全部":
            # 「全部」不筛掉任何卡片，无法用状态文案当判据；但切回来时列表仍会
            # 重建，读得太早会拿到上一个筛选的残留列表。上面的 _applied 只保证
            # 按钮态切了，这里再等「卡片数连续两次采样一致」，即渲染已稳定。
            def _stable(d):
                n = len(d.find_elements(*self.TASK_CARDS))
                if n == 0:
                    return bool(d.find_elements(By.CSS_SELECTOR, ".empty"))
                time.sleep(0.15)
                return len(d.find_elements(*self.TASK_CARDS)) == n
            self.wait.until(_stable)
            return

        def _filtered(d):
            cards = d.find_elements(*self.TASK_CARDS)
            if not cards:
                return bool(d.find_elements(By.CSS_SELECTOR, ".empty"))
            return all(status_text in (c.text or "") for c in cards)
        self.wait.until(_filtered)

    _DIAG_JS = """
    const want = arguments[0];
    const bs = [...document.querySelectorAll("div.card button")];
    const t = bs.filter(b => b.textContent.trim() === want)[0];
    const out = {buttons: bs.map(b => b.textContent.trim() + "=" + b.className)};
    if (t) {
        const r = t.getBoundingClientRect();
        out.point = [Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2)];
        const e = document.elementFromPoint(out.point[0], out.point[1]);
        out.hit = e ? e.tagName + "." + e.className : "null";
        const cs = getComputedStyle(t);
        out.pointer_events = cs.pointerEvents;
    }
    out.viewport = [window.innerWidth, window.innerHeight];
    out.scroll = [window.scrollX, window.scrollY];
    out.vue = !!(document.querySelector("#app") && document.querySelector("#app").__vue_app__);
    return JSON.stringify(out);
    """

    def _filter_diag(self, status_text):
        """点击无效时的现场快照：按钮 class、点击坐标命中了谁、视口、Vue 是否挂载"""
        try:
            return self.driver.execute_script(self._DIAG_JS, status_text)
        except Exception as e:
            return f"（现场采集失败：{type(e).__name__}: {e}）"

    def task_nos(self):
        return [c.find_element(By.XPATH, ".//span[contains(@style,'monospace')]").text
                for c in self.findElements(self.TASK_CARDS)]

    def card_tags(self, task_no):
        card = self.findElement((By.XPATH,
            "//div[@class='card'][.//span[contains(@style,'monospace') and normalize-space(.)='%s']]"
            % task_no))
        return card.text

    # ===== 详情弹层 =====
    def open_task(self, task_no):
        """点开任务详情弹层。卡片可能被固定底栏遮挡（430px 视口）→ JS 点击兜底。

        点击后必须**确认弹层真的出现**再返回：前端 openDetail() 是异步接口，
        点击若落在 Vue handler 绑定之前（或请求未回），弹层不会出现，
        原实现只 sleep(0.5) 就往下走，导致 c3~c9 全部卡在等弹层 10 秒超时。
        这里最多重试 3 次，每次用短超时探测，最后一次抛原始异常。
        """
        card = self.findElement((By.XPATH,
            "//div[@class='card'][.//span[contains(@style,'monospace') and normalize-space(.)='%s']]"
            % task_no))
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", card)
        time.sleep(0.3)
        last_err = None
        # 2026-12-12 第二轮修复：原实现只在**原生 click 抛异常**时才走 JS click。
        # 云端实测是「原生 click 不抛异常但也没生效」，于是三次重试全是原生 click，
        # JS 兜底一次都没跑过 → c3~c9 七条全红。改成两种点法交替。
        for attempt in range(3):
            try:
                if attempt % 2 == 0:
                    card.click()
                else:
                    self.driver.execute_script("arguments[0].click();", card)
            except Exception as e:
                last_err = e
                try:
                    self.driver.execute_script("arguments[0].click();", card)
                except Exception as e2:
                    last_err = e2
            try:
                WebDriverWait(self.driver, 4).until(
                    EC.visibility_of_element_located(self.DETAIL_SHEET))
                if attempt > 0:
                    Tools.log(f"任务 {task_no} 详情弹层第 {attempt + 1} 次尝试才打开")
                return
            except Exception as e:
                last_err = e
                time.sleep(0.3)
        raise last_err

    def close_detail(self):
        self.click(self.DETAIL_CLOSE)

    def depart(self):
        """确认出发：点「确认出发」→ 等页面内确认弹层(#ca-ok) → 点确定 → 等 toast

        2026-12-12 第三轮修复（云端 ui-nightly-31 定论）：原来用 _click_in_sheet
        + self.click(CONFIRM_OK) + sleep(0.8)，而 _click_in_sheet 的 JS 兜底写在
        except 里——原生 click 不生效也不抛异常，兜底永不触发，随后等 #ca-ok
        空等 10s 超时（c3/c4 即此，faildom 里 #ca-ok 只出现在 <script> 字符串中，
        证明 confirmAction() 从未被调用）。改为点击必须验证生效。
        """
        self.click_until(self.DEPART_BTN,
                         EC.visibility_of_element_located(self.CONFIRM_OK), "确认出发")
        self.click_until(self.CONFIRM_OK,
                         self.any_of(EC.visibility_of_element_located(self.TOAST),
                                     EC.invisibility_of_element_located(self.CONFIRM_OK)),
                         "出发确认弹层-确定")

    def arrive(self):
        """确认到达：同 depart，点完必须等到确认弹层真出现"""
        self.click_until(self.ARRIVE_BTN,
                         EC.visibility_of_element_located(self.CONFIRM_OK), "确认到达")
        self.click_until(self.CONFIRM_OK,
                         self.any_of(EC.visibility_of_element_located(self.TOAST),
                                     EC.invisibility_of_element_located(self.CONFIRM_OK)),
                         "到达确认弹层-确定")

    # ===== 温控上报 =====
    def report_temp(self, temp, humidity=None, station_text=None, confirm_oor=False):
        """填写并提交温控上报。
        confirm_oor=True：温度越界时在页面内确认弹层点「确认」
        返回 toast 文本（上报后弹层不关闭，toast 可读）"""
        self.input(self.TEMP_INPUT, temp)
        if humidity is not None:
            self.input(self.HUMIDITY_INPUT, humidity)
        if station_text:
            sel = self.findElement(self.STATION_SELECT)
            opt = sel.find_element(By.XPATH,
                ".//option[contains(normalize-space(.),'%s')]" % station_text)
            self.click(opt)
        # 点「上报温度」后：正常温度直接出 toast；越界温度先出「该温度越界」预提醒
        # + 确认弹层。两种结果都算这一下点生效，所以用 any_of。
        self.click_until(self.REPORT_BTN,
                         self.any_of(EC.visibility_of_element_located(self.TOAST),
                                     EC.visibility_of_element_located(self.OUT_WARN)),
                         "上报温度")
        if confirm_oor and self.isElementExist(self.OUT_WARN):
            self.click_until(self.CONFIRM_OK,
                             EC.visibility_of_element_located(self.TOAST), "越界确认-坚持提交")
        self.waitForElementVisible(self.TOAST)
        return self.get_toast()

    def get_toast(self):
        return self.findElement(self.TOAST).text

    # ===== 消息中心 =====
    def unread_badge(self):
        """未读红点数字（异步加载，最多等 6s；无红点返回 None）"""
        from selenium.webdriver.support.ui import WebDriverWait
        try:
            el = WebDriverWait(self.driver, 6).until(
                lambda d: d.find_elements(*self.MSG_BADGE) or False)
            return el[0].text
        except Exception:
            return None

    def open_messages(self):
        # 铃铛是纯 H5 span，原生 click 同样会静默失点（ui-nightly-31 c8 现场：
        # toast 计数 0、无消息面板）。点完必须验到面板出现。
        self.click_until(self.MSG_BELL,
                         EC.visibility_of_element_located(self.MSG_PANEL), "打开消息中心")
        time.sleep(0.4)
