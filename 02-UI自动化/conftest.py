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
