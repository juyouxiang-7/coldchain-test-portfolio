import time

from selenium.common import InvalidSessionIdException, NoSuchElementException, TimeoutException
from selenium.webdriver import ActionChains, Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.select import Select
from selenium.webdriver.support.ui import WebDriverWait

from config import EXPLICIT_WAIT
from tools import Tools


class BasePage:
    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, EXPLICIT_WAIT)

    # ========== 等待封装 ==========
    def waitForElementPresence(self, locator):
        """等元素出现在 DOM（不要求可见）"""
        ele = self.wait.until(EC.presence_of_element_located(locator))
        Tools.log(f"等待元素存在DOM：{locator}")
        return ele

    def waitForElementVisible(self, locator):
        """等元素可见——这是名字真正的语义"""
        ele = self.wait.until(EC.visibility_of_element_located(locator))
        Tools.log(f"等待元素可见：{locator}")
        return ele

    def waitForElementInvisible(self, locator):
        """等元素不可见"""
        ele = self.wait.until(EC.invisibility_of_element_located(locator))
        Tools.log(f"等待元素不可见：{locator}")
        return ele

    def waitForElementClickable(self, locator):
        """等元素可点击"""
        ele = self.wait.until(EC.element_to_be_clickable(locator))
        Tools.log(f"等待元素可点击：{locator}")
        return ele

    def waitForPageLoad(self):
        """等页面加载完成"""
        self.wait.until(lambda d: d.execute_script("return document.readyState") == "complete")
        Tools.log("页面加载完成")

    def waitForTextInElement(self, locator, text):
        """等元素中出现指定文本"""
        self.wait.until(EC.text_to_be_present_in_element(locator, text))
        Tools.log(f"元素 {locator} 中出现文本：{text}")

    # ========== 元素定位 ==========
    def findElement(self, locator):
        """定位单个元素，直接走显式等待"""
        try:
            ele = self.waitForElementVisible(locator)
            Tools.log(f"定位元素成功 {locator}")
            return ele
        except InvalidSessionIdException:
            Tools.log(f"定位元素失败 {locator}：浏览器 session 已断开")
            raise
        except Exception as e:
            Tools.log(f"定位元素失败 {locator}, 异常:{e}")
            try:
                Tools.takeScreenshot(self.driver, "find_element_error")
            except Exception as e2:
                Tools.log(f"截图失败：{e2}")
            raise

    def findElementInvisible(self, locator):
        try:
            ele = self.waitForElementInvisible(locator)
            Tools.log(f"定位元素成功 {locator}")
            return ele
        except Exception as e:
            Tools.log(f"定位元素失败 {locator}, 异常:{e}")
            Tools.takeScreenshot(self.driver, "find_element_invisible_error")
            raise

    def findElements(self, locator):
        try:
            eles = self.driver.find_elements(*locator)
            Tools.log(f"定位元素成功 {locator}")
            return eles
        except Exception as e:
            Tools.log(f"定位元素失败 {locator}, 异常:{e}")
            Tools.takeScreenshot(self.driver, "find_elements_error")
            raise

    # ========== 基础操作 ==========
    def click(self, locator):
        ele = self.waitForElementClickable(locator)
        ele.click()
        Tools.log(f"点击元素 {locator}")

    # ========== 点击必须验证生效（H5 静默失点专用） ==========
    @staticmethod
    def any_of(*conditions):
        """把多个 EC 条件组合成「任一满足」。

        典型用法：「点完上报，正常温度直接出 toast，越界温度先出预提醒」——
        两种结果都算点生效，不该写死其中一种。
        """
        def _matched(driver):
            for cond in conditions:
                try:
                    if cond(driver):
                        return True
                except Exception:
                    continue
            return False
        return _matched

    def click_until(self, target, expect, desc="", attempts=2, probe_timeout=2, scroll=True):
        """点击并验证「点击真的生效」：不生效就换 JS click，仍不生效立刻抛现场。

        为什么需要它（2026-12-12 云端 ui-nightly-31 定论）：
          H5 页面里 ele.click() 会**不抛异常但也没生效**——事件没有送到节点上，
          Vue 的 @click 不触发。原实现把 JS click 兜底写在 except 分支里，而
          except 永远不执行，于是白白空等 10 秒；报错点落在下游「等弹层/等 toast」
          那一步，读起来像「弹层没出来」，真相是「上游那一下根本没点上」。
          这里把「点」和「验证生效」绑成一步，兜底不再依赖异常。

        :param target: 定位器元组（推荐，重试时会重新查找），或已有 WebElement
        :param expect: 期望条件，任何 callable(driver)——EC.xxx(locator) 直接用
        :param desc: 动作名，只用于日志与报错文案
        :param attempts: 最多点几次（第 1 次原生 click，第 2 次 JS click）
        :param probe_timeout: 每次点击后验证期望的窗口（秒）
        :param scroll: 点击前先滚动到视野中央（底部抽屉按钮会被视口裁剪）
        """
        locator = target if isinstance(target, (tuple, list)) else None
        last = None
        for attempt in range(1, attempts + 1):
            try:
                ele = self.findElement(locator) if locator else target
            except Exception as e:
                raise AssertionError(
                    f"点击「{desc}」前找不到目标元素 {locator}。现场：{self._click_diag()}") from e
            # 守卫：期望条件若在点击前就成立，这次点击是否生效就无法判定（2026-12-12 c6 踩过：
            # 用「该温度越界」预提醒当判据，输入 99 后它已可见，点击静默失败也会被当成成功）。
            try:
                if expect(self.driver):
                    Tools.log(f"⚠️ 点击「{desc}」的期望条件在点击前已满足，无法据此判定点击是否生效，"
                              f"请改用「点击后才可能出现」的条件")
            except Exception:
                pass
            if scroll:
                try:
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView({block:'center'});", ele)
                    time.sleep(0.2)
                except Exception:
                    pass
            try:
                if attempt == 1:
                    ele.click()
                else:
                    # 元素级点击：绕过坐标命中与遮挡判断，直接把事件派发到节点。
                    self.driver.execute_script("arguments[0].click();", ele)
            except Exception as e:
                last = e
                Tools.log(f"点击「{desc}」第 {attempt} 次抛异常：{type(e).__name__}: {e}")
                continue
            try:
                WebDriverWait(self.driver, probe_timeout).until(expect)
            except TimeoutException as e:
                last = e
                Tools.log(f"点击「{desc}」第 {attempt} 次已发出，但期望 {probe_timeout}s 内未出现")
                continue
            if attempt > 1:
                Tools.log(f"点击「{desc}」原生 click 未生效，改用 JS click 后生效")
            Tools.log(f"点击「{desc}」生效")
            return ele
        raise AssertionError(
            f"点击「{desc}」{attempts} 次均未生效（原生 click + JS click 都试过）。"
            f"现场：{self._click_diag()}") from last

    _CLICK_DIAG_JS = """
    const vis = el => {
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden';
    };
    const out = {url: location.href};
    out.vue_mounted = !!(document.querySelector('#app') && document.querySelector('#app').__vue_app__);
    out.visible_buttons = [...document.querySelectorAll('button')].filter(vis)
        .map(b => (b.textContent || '').replace(/\\s+/g, '').slice(0, 16)).slice(0, 20);
    out.toasts = [...document.querySelectorAll('.toast')].map(t => (t.textContent || '').trim());
    out.confirm_dialog = {ok: !!document.querySelector('#ca-ok'),
                          no: !!document.querySelector('#ca-no')};
    out.cards = document.querySelectorAll('div.card').length;
    out.empty_placeholder = !!document.querySelector('.empty');
    out.viewport = [window.innerWidth, window.innerHeight];
    const mid = document.elementFromPoint(window.innerWidth / 2, window.innerHeight / 2);
    out.center_hit = mid ? mid.tagName + '.' + mid.className : 'null';
    return JSON.stringify(out);
    """

    def _click_diag(self):
        """点击无效时的现场快照：可见按钮清单 / toast / 确认弹层 / 卡片数 / 视口"""
        try:
            return self.driver.execute_script(self._CLICK_DIAG_JS)
        except Exception as e:
            return f"（现场采集失败：{type(e).__name__}: {e}）"

    def input(self, locator, value):
        """
        输入通用方法：
        - 优先 clear + send_keys
        - 若 clear 报错（如 readonly、number 等），退回到 Ctrl+A 全选后输入
        注意：不校验值是否真的进了 DOM。H5 表单请用 input_verified()。
        """
        ele = self.findElement(locator)
        try:
            ele.clear()
        except Exception:
            ele.send_keys(Keys.CONTROL, "a")
        ele.send_keys(str(value))
        Tools.log(f"输入内容：{value}")

    def input_verified(self, locator, value, desc="", attempts=3, settle=0.25):
        """输入并校验「值真的进了输入框」——H5 静默失键专用。

        为什么需要（2026-12-12 云端 ui-nightly c5/c6/c9）：send_keys 不抛异常，
        值却没落到 DOM 上，点提交时前端读到 null → toast「请输入温度」，
        报错信息看起来像产品 bug，实际是测试输入没生效。
        校验读的是 input.value（DOM 真值）而不是框架状态，能区分两种情况：
          - value 为空 → 键根本没落进节点（本方法会重试 + JS 兜底）
          - value 正确但提示仍报错 → 前端 v-model 未同步，属于产品缺陷，应暴露
        另：调用前若值已就位则直接返回，可安全地当作「提交前再确认一次」使用。
        """
        value = str(value)
        ele = self.findElement(locator)
        if (ele.get_attribute("value") or "") == value:
            Tools.log(f"输入「{desc}」已就位：{value}（跳过重复输入）")
            return ele
        for attempt in range(1, attempts + 1):
            ele = self.findElement(locator)
            try:
                ele.clear()
            except Exception:
                ele.send_keys(Keys.CONTROL, "a")
            ele.send_keys(value)
            time.sleep(settle)
            actual = ele.get_attribute("value") or ""
            if actual == value:
                Tools.log(f"输入「{desc}」= {value}（第 {attempt} 次校验通过）")
                return ele
            Tools.log(f"输入「{desc}」未落地：期望 {value!r}，实际 {actual!r}（第 {attempt} 次）")
            time.sleep(0.2)
        # 最后一招：JS 赋值 + 派发 input/change，让 Vue 的 v-model 收到变更
        ele = self.findElement(locator)
        self.driver.execute_script(
            "arguments[0].value = arguments[1];"
            "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));"
            "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));", ele, value)
        time.sleep(settle)
        actual = ele.get_attribute("value") or ""
        if actual == value:
            Tools.log(f"输入「{desc}」原生键入无效，JS 赋值 + input 事件后生效")
            return ele
        raise AssertionError(
            f"输入「{desc}」失败：期望 {value!r}，实际 {actual!r}"
            f"（原生键入 {attempts} 次 + JS 赋值都试过）。现场：{self._click_diag()}")

    # ========== 页面操作 ==========
    def scroll_page(self, direction="down", distance=500):
        if direction == "down":
            self.driver.execute_script(f"window.scrollBy(0, {distance});")
        elif direction == "up":
            self.driver.execute_script(f"window.scrollBy(0, -{distance});")
        elif direction == "bottom":
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        elif direction == "top":
            self.driver.execute_script("window.scrollTo(0, 0);")
        Tools.log(f"页面滚动：{direction}")

    def switch_frame(self, frame_locator):
        self.driver.switch_to.frame(self.findElement(frame_locator))
        Tools.log("切换frame")

    def switch_default_frame(self):
        self.driver.switch_to.default_content()
        Tools.log("切换默认frame")

    def switch_window(self, index=-1, timeout=10):
        """切窗口：先等窗口数量 >= 2，再切"""
        WebDriverWait(self.driver, timeout).until(lambda d: len(d.window_handles) > 1)
        handles = self.driver.window_handles
        self.driver.switch_to.window(handles[index])
        Tools.log("切换窗口")

    def hover_and_click(self, hover_locator, click_locator, timeout=10):
        """悬停后点击"""
        hover_ele = self.findElement(hover_locator)
        ActionChains(self.driver).move_to_element(hover_ele).perform()
        click_ele = WebDriverWait(self.driver, timeout).until(
            EC.element_to_be_clickable(click_locator)
        )
        click_ele.click()
        Tools.log("悬停并点击成功")

    # ========== 下拉框 ==========
    def select_dropdown(self, locator, value):
        Select(self.findElement(locator)).select_by_visible_text(value)
        Tools.log(f"下拉选择：{value}")

    def select_dropdown_by_value(self, locator, value):
        Select(self.findElement(locator)).select_by_value(value)
        Tools.log(f"下拉选择value：{value}")

    def select_dropdown_by_index(self, locator, index):
        Select(self.findElement(locator)).select_by_index(index)
        Tools.log(f"下拉选择index：{index}")

    # ========== alert ==========
    def wait_alert(self, timeout=10):
        return WebDriverWait(self.driver, timeout).until(EC.alert_is_present())

    def accept_alert(self, timeout=10):
        self.wait_alert(timeout).accept()

    def dismiss_alert(self, timeout=10):
        self.wait_alert(timeout).dismiss()

    def get_alert_text(self, timeout=10):
        return self.wait_alert(timeout).text

    # ========== 网络模拟（CDP 版） ==========
    def cut_net(self):
        """模拟断网（Selenium 4 推荐用 CDP）"""
        self.driver.execute_cdp_cmd("Network.enable", {})
        self.driver.execute_cdp_cmd("Network.emulateNetworkConditions", {
            "offline": True,
            "latency": 0,
            "downloadThroughput": 0,
            "uploadThroughput": 0,
        })

    def restore_net(self):
        self.driver.execute_cdp_cmd("Network.emulateNetworkConditions", {
            "offline": False,
            "latency": 0,
            "downloadThroughput": -1,
            "uploadThroughput": -1,
        })

    # ========== 瞬时提示读取 ==========
    def read_toast(self, locator, timeout=10, interval=0.2):
        """观察窗口读取 toast：窗口内持续采样，返回最后一次观察到的文本。

        为什么不用 findElement：它带 10s 显式等待且定位失败会截图，轮询时会在
        「提示尚未出现 / 已消失」阶段反复空等并刷日志；这里直接 find_elements
        取当前值（框架未开隐式等待，调用立即返回）。

        为什么不用「首次命中即返回」：toast 由 JS 动态创建、2.5s 后移除，操作
        前后可能多条并存——上一步「添加成功」还没消失就触发下一步操作时，首
        命中必然抢读到旧文案（2026-11-22 全量回归 test_04、test_03 均踩过）。
        取窗口内最后一次观察值 = 最新一条提示。

        新页面一律复用本方法，不要在页面对象里另写轮询。
        """
        import time as _time
        end = _time.time() + timeout
        last = ""
        while _time.time() < end:
            for ele in self.driver.find_elements(*locator):
                try:
                    t = (ele.text or "").strip()
                except Exception:
                    continue
                if t:
                    last = t
            _time.sleep(interval)
        return last

    # ========== 断言辅助 ==========
    def isElementExist(self, locator):
        try:
            self.findElement(locator)
            return True
        except (NoSuchElementException, TimeoutException):
            return False

    def getPageTitle(self):
        title = self.driver.title
        Tools.log(f"页面标题:{title}")
        return title

    def getCurrentUrl(self):
        url = self.driver.current_url
        Tools.log(f"当前url:{url}")
        return url