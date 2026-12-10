import pytest
import os

# 环境代理治理（必须先于 selenium 导入执行）：
# http_proxy 等环境变量会让 urllib3 把发往本机 chromedriver 的 WebDriver 协议请求
# 也路由进代理，代理对 loopback 转发不稳定 → chromedriver 报 "unhandled request"。
for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
    os.environ.pop(_k, None)
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"

from selenium import webdriver
from selenium.webdriver.chrome.options import Options

from page.backend_index_page import BackendIndexPage
from page.backend_login_page import BackendLoginPage
import config
from tools import Tools
import time

# 导入时显式创建目录，避免在 config 模块里产生副作用
config.init_dir()

@pytest.fixture(scope="function")
def get_driver():
    """每个用例一个独立 Chrome，结束后自动关闭"""
    opt = Options()
    opt.add_argument("--start-maximized")
    opt.add_experimental_option("excludeSwitches", ["enable-logging"])
    # 被测系统是本机部署：浏览器导航强制直连（与上方环境变量清理双保险）
    opt.add_argument("--no-proxy-server")
    if config.HEADLESS:
        opt.add_argument("--headless=new")
        opt.add_argument("--disable-gpu")
        opt.add_argument("--window-size=1920,1080")
        # 云端 runner（Linux 容器环境）必需：没有沙箱权限、/dev/shm 默认只有 64MB，
        # 不加这两个参数 Chrome 会直接崩在启动阶段。本地 Windows 加上也无害。
        opt.add_argument("--no-sandbox")
        opt.add_argument("--disable-dev-shm-usage")

    # 优先使用本地缓存 chromedriver（同主版本），跳过 Selenium Manager 联网检查——
    # 2026-11-21 实测：googlechromelabs.github.io 请求超时导致每次启动白等 ~300s
    # （单套件 2 条用例跑了 10 分钟）。缓存 driver 与本机 Chrome 主版本匹配时零联网启动。
    import glob as _glob
    from selenium.webdriver.chrome.service import Service as _Service
    driver = None
    _cached = sorted(
        _glob.glob(os.path.expanduser("~/.cache/selenium/chromedriver/win64/*/chromedriver.exe")),
        key=os.path.getmtime, reverse=True)
    for _cd in _cached:
        try:
            driver = webdriver.Chrome(service=_Service(_cd), options=opt)
            break
        except Exception:
            continue
    if driver is None:
        driver = webdriver.Chrome(options=opt)  # 兜底：走 Selenium Manager（需联网）
    # 兼容性说明：chromedriver 156 与 Selenium 4.52 的 SET_TIMEOUTS 命令存在
    # "unhandled request" 兼容缺陷，且该命令失败会污染整个会话（后续命令全部报错）。
    # 隐式等待默认值本就是 0（框架依赖显式等待），因此跳过这两个设置，行为等价。
    # 如驱动版本修复后可恢复：
    #   driver.implicitly_wait(config.IMPLICIT_WAIT)
    #   driver.set_page_load_timeout(30)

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
    """用例失败时自动截图，并把路径挂到报告上"""
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" and rep.failed:
        driver = item.funcargs.get("get_driver")
        if driver is not None:
            try:
                filename = f"FAIL_{item.name}_{int(time.time())}"
                Tools.takeScreenshot(driver, filename)
            except Exception as e:
                print(f"失败截图异常：{e}")

# ================= H5（m/ 目录）移动端基建（P1 批次 2026-11-21） =================
@pytest.fixture(scope="function")
def m_driver(get_driver):
    """H5 移动端视口（430px 一档）：复用同一 Chrome，仅改窗口尺寸"""
    driver = get_driver
    driver.set_window_size(430, 930)
    return driver
