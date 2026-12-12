import pytest
import os

# 建 driver 的唯一入口（内部已完成代理环境变量清理，必须先于 selenium 导入执行）
from driver_factory import make_driver

from page.backend_index_page import BackendIndexPage
from page.backend_login_page import BackendLoginPage
import config
from tools import Tools
import time

# 导入时显式创建目录，避免在 config 模块里产生副作用
config.init_dir()

# 失败现场落盘目录：放在 report 下面，随 artifact（02-UI自动化/report/）一起上传
FAIL_DOM_PATH = os.path.join(config.REPORT_PATH, "faildom")

@pytest.fixture(scope="function")
def get_driver():
    """每个用例一个独立 Chrome，结束后自动关闭"""
    driver = make_driver()
    yield driver
    driver.quit()


@pytest.fixture(scope="function")
def bk_login(get_driver):
    """登录后台，返回登录页对象（已登录状态）"""
    page = BackendLoginPage(get_driver)
    page.open_url()
    page.login(config.LOGIN_USERNAME, config.LOGIN_PASSWORD)
    return page

@pytest.fixture(scope="function")
def bk_index(get_driver, bk_login):
    """打开后台首页"""
    page = BackendIndexPage(get_driver)
    page.open_url()
    return page

@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """用例失败时自动截图，并落盘失败瞬间的 DOM 与浏览器控制台。

    为什么除了截图还要落 DOM（2026-12-12 补）：
      夜间回归 c1~c9 连续三轮稳定 9 条 TimeoutException，message 全为空，
      junit xml 的栈尾只有 selenium wait.py:121，看不到是哪个 page 方法、
      在等什么条件超时 —— 每轮都只能靠猜。截图只能证明"页面画成什么样"，
      证明不了"DOM 里到底有没有那个元素"，两者缺失时无法定因。
      → 失败时必须同时存 page_source（真实 DOM）和 console（Vue/JS/接口报错）。
    """
    outcome = yield
    rep = outcome.get_result()
    # setup 也要抓：fixture 里建 driver / 造数一崩，用例根本进不到 call 阶段，
    # 只判 call 的话这种情况一张图、一份 DOM 都不会留下（2026-12-12 实测踩到）。
    if rep.when in ("setup", "call") and rep.failed:
        driver = getattr(item, "funcargs", {}).get("get_driver")
        if driver is not None:
            stamp = int(time.time())
            filename = f"FAIL_{item.name}_{stamp}"
            try:
                Tools.takeScreenshot(driver, filename)
            except Exception as e:
                print(f"失败截图异常：{e}")

            # DOM 快照：用来验证定位器到底匹配到什么、目标元素是否真的渲染出来
            try:
                os.makedirs(FAIL_DOM_PATH, exist_ok=True)
                with open(os.path.join(FAIL_DOM_PATH, f"{filename}.html"),
                          "w", encoding="utf-8") as f:
                    f.write(driver.page_source)
            except Exception as e:
                print(f"失败 DOM 落盘异常：{e}")

            # 浏览器控制台：Vue 运行时异常、接口 4xx/5xx、JS 报错都在这里
            try:
                logs = driver.get_log("browser")
                with open(os.path.join(FAIL_DOM_PATH, f"{filename}.log"),
                          "w", encoding="utf-8") as f:
                    f.write("\n".join(f"[{x['level']}] {x['message']}" for x in logs)
                            or "（无控制台输出）")
            except Exception as e:
                print(f"控制台日志落盘异常：{e}")

# ================= H5（m/ 目录）移动端基建（P1 批次 2026-11-21） =================
@pytest.fixture(scope="function")
def m_driver(get_driver):
    """H5 移动端视口（430px 一档）：复用同一 Chrome，仅改窗口尺寸"""
    driver = get_driver
    driver.set_window_size(430, 930)
    return driver
