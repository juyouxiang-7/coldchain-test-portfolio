# -*- coding: utf-8 -*-
"""Chrome 实例工厂（唯一入口）

为什么单独抽出来：
  2026-12-11 云端夜间回归 5 条 ERROR（session not created: Chrome instance exited），
  根因是 test_05_temperature.py 的模块级 fixture 自己 new 了一个 Chrome，
  只写了 --start-maximized，**漏了 headless / --no-sandbox / --disable-dev-shm-usage**。
  本地 Windows 有图形界面所以跑得通，CI 是 Linux 无头容器，Chrome 直接崩在启动阶段。

  → 建 driver 的代码只能有一份。任何 fixture 需要独立 driver 时，调 make_driver()。

环境代理治理必须在导入 selenium 之前执行（模块顶层即做），否则 urllib3 会把
发往本机 chromedriver 的 WebDriver 协议请求也路由进代理，chromedriver 报
"unhandled request"。
"""
import glob as _glob
import os

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
    os.environ.pop(_k, None)
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

import config


def make_driver():
    """创建 Chrome 实例。headless 参数按 config.HEADLESS 统一装配，不允许多处各写一份。"""
    opt = Options()
    opt.add_argument("--start-maximized")
    opt.add_experimental_option("excludeSwitches", ["enable-logging"])
    # 被测系统是本机部署：浏览器导航强制直连（与环境变量清理双保险）
    opt.add_argument("--no-proxy-server")
    # 浏览器控制台日志：供 conftest 失败现场取证用（driver.get_log("browser")）。
    # 说明（2026-12-12 实测）：本机 selenium 4.47 + Chrome 不设这个 capability
    # 也能取到 browser log；显式声明是为了不依赖驱动的默认行为，
    # 云端 selenium 4.55 上跨版本更稳。副作用仅有日志缓冲，不影响用例。
    opt.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    if config.HEADLESS:
        opt.add_argument("--headless=new")
        opt.add_argument("--disable-gpu")
        opt.add_argument("--window-size=1920,1080")
        # 云端 runner（Linux 容器）必需：无沙箱权限、/dev/shm 默认只有 64MB。
        # 不加这两个参数 Chrome 会直接崩在启动阶段；本地 Windows 加上也无害。
        opt.add_argument("--no-sandbox")
        opt.add_argument("--disable-dev-shm-usage")

    # 优先使用本地缓存 chromedriver（同主版本），跳过 Selenium Manager 联网检查——
    # 2026-11-21 实测：googlechromelabs.github.io 请求超时导致每次启动白等 ~300s。
    # 缓存路径仅 Windows 存在；Linux/CI 下 glob 为空，自动走兜底 Selenium Manager。
    driver = None
    cached = sorted(
        _glob.glob(os.path.expanduser("~/.cache/selenium/chromedriver/win64/*/chromedriver.exe")),
        key=os.path.getmtime, reverse=True)
    for cd in cached:
        try:
            driver = webdriver.Chrome(service=Service(cd), options=opt)
            break
        except Exception:
            continue
    if driver is None:
        driver = webdriver.Chrome(options=opt)  # 兜底：走 Selenium Manager

    # 兼容性说明：chromedriver 156 与 Selenium 4.52 的 SET_TIMEOUTS 命令存在
    # "unhandled request" 兼容缺陷，且该命令失败会污染整个会话（后续命令全部报错）。
    # 隐式等待默认值本就是 0（框架依赖显式等待），因此跳过这两个设置，行为等价。
    return driver
