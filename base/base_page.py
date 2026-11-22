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

    def input(self, locator, value):
        """
        输入通用方法：
        - 优先 clear + send_keys
        - 若 clear 报错（如 readonly、number 等），退回到 Ctrl+A 全选后输入
        """
        ele = self.findElement(locator)
        try:
            ele.clear()
        except Exception:
            ele.send_keys(Keys.CONTROL, "a")
        ele.send_keys(str(value))
        Tools.log(f"输入内容：{value}")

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