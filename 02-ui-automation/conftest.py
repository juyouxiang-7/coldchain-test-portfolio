"""全局夹具与失败现场留存。

- 登录态：admin / viewer 在 session 级各登录一次，storage_state 存 `.auth/`，用例里按需开新 context 复用。
- 页面夹具：admin_page / viewer_page / anon_page / h5_page / h5_pages / fresh_page。
- 失败现场：失败用例自动把当前所有活跃页面截图 + 浏览器 console/pageerror/requestfailed 日志
  写到 `reports/artifacts/<用例>/`，并内嵌进 pytest-html 报告（`reports/report.html`）。
"""
import base64
import json
import platform
import re
import time
from pathlib import Path

import pytest

from config import (ARTIFACTS_DIR, AUTH_DIR, BASE_URL, DRIVER_PASSWORD,
                    DRIVER_USERNAME, LOGIN_PASSWORD, LOGIN_USERNAME,
                    REPORTS_DIR, SUPPLIER_PASSWORD, SUPPLIER_USERNAME,
                    VIEWER_PASSWORD, VIEWER_USERNAME)
from pages.backend import LoginPage

_ACTIVE_PAGES = []  # 当前用例内仍存活的 (page, label, logs) 记录
_SESSION_STARTED = time.time()


def _slug(nodeid: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", nodeid).strip("_")[:150]


def _register_page(page, label: str) -> None:
    """挂监听收集浏览器端日志（不改变页面行为），并登记到失败截图列表。"""
    logs = []

    def _on_console(msg):
        try:
            logs.append(f"[console.{msg.type}] {msg.text}")
        except Exception:
            pass

    def _on_pageerror(err):
        try:
            logs.append(f"[pageerror] {err}")
        except Exception:
            pass

    def _on_requestfailed(req):
        try:
            logs.append(f"[requestfailed] {req.method} {req.url} :: {req.failure}")
        except Exception:
            pass

    try:
        page.on("console", _on_console)
        page.on("pageerror", _on_pageerror)
        page.on("requestfailed", _on_requestfailed)
    except Exception:
        pass
    _ACTIVE_PAGES.append({"page": page, "label": label, "logs": logs})


def _login_and_save(browser, username, password, file_name):
    """session 级登录一次并落 storage_state；走 LoginPage 页面对象，不在夹具里写裸定位。"""
    AUTH_DIR.mkdir(exist_ok=True)
    ctx = browser.new_context(base_url=BASE_URL)
    try:
        page = ctx.new_page()
        page.set_default_timeout(10000)
        LoginPage(page).login(username, password)
        ctx.storage_state(path=str(AUTH_DIR / file_name))
    finally:
        ctx.close()
    return AUTH_DIR / file_name


@pytest.fixture(scope="session")
def admin_state(browser):
    return _login_and_save(browser, LOGIN_USERNAME, LOGIN_PASSWORD, "admin.json")


@pytest.fixture(scope="session")
def viewer_state(browser):
    return _login_and_save(browser, VIEWER_USERNAME, VIEWER_PASSWORD, "viewer.json")


@pytest.fixture(scope="session")
def driver_credentials():
    return DRIVER_USERNAME, DRIVER_PASSWORD


@pytest.fixture(scope="session")
def supplier_credentials():
    return SUPPLIER_USERNAME, SUPPLIER_PASSWORD


def _new_page(browser, state_path=None, viewport=None, label="page"):
    kwargs = {"base_url": BASE_URL}
    if state_path:
        kwargs["storage_state"] = json.loads(Path(state_path).read_text(encoding="utf-8"))
    if viewport:
        kwargs["viewport"] = viewport
    ctx = browser.new_context(**kwargs)
    page = ctx.new_page()
    page.set_default_timeout(10000)
    _register_page(page, label)
    return ctx, page


def _close_all(ctxs):
    for ctx in ctxs:
        try:
            ctx.close()
        except Exception:
            pass


@pytest.fixture
def admin_page(browser, admin_state):
    ctx, page = _new_page(browser, admin_state, label="admin")
    yield page
    _close_all([ctx])


@pytest.fixture
def viewer_page(browser, viewer_state):
    ctx, page = _new_page(browser, viewer_state, label="viewer")
    yield page
    _close_all([ctx])


@pytest.fixture
def anon_page(browser):
    ctx, page = _new_page(browser, label="anon")
    yield page
    _close_all([ctx])


@pytest.fixture
def h5_page(browser):
    ctx, page = _new_page(browser, viewport={"width": 430, "height": 930}, label="h5")
    yield page
    _close_all([ctx])


@pytest.fixture
def h5_pages(browser):
    """一条用例内需要多个 H5 角色会话时使用：每次调用开一个独立 context 的 430 宽页面。"""
    ctxs = []

    def _new():
        ctx, page = _new_page(browser, viewport={"width": 430, "height": 930},
                              label=f"h5-{len(ctxs) + 1}")
        ctxs.append(ctx)
        return page

    yield _new
    _close_all(ctxs)


@pytest.fixture
def fresh_page(browser):
    """需要未登录/重新登录的全新浏览器会话时使用（替代用例里手写 browser.new_context）。

    用法：`page = fresh_page()` 或 `page = fresh_page(state_path=admin_state)`；
    用例结束由夹具统一 close，无需手写 try/finally 关 context。
    """
    ctxs = []

    def _open(state_path=None, viewport=None, label=None):
        ctx, page = _new_page(browser, state_path=state_path, viewport=viewport,
                              label=label or f"fresh-{len(ctxs) + 1}")
        ctxs.append(ctx)
        return page

    yield _open
    _close_all(ctxs)


# ---------- pytest 钩子：失败现场 + 报告元数据 + 运行摘要 ----------

def pytest_runtest_setup(item):
    _ACTIVE_PAGES.clear()


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if not rep.failed or rep.when not in ("setup", "call"):
        return
    if not _ACTIVE_PAGES:
        return
    try:
        out_dir = ARTIFACTS_DIR / _slug(item.nodeid)
        out_dir.mkdir(parents=True, exist_ok=True)
        meta_lines = [f"test: {item.nodeid}", f"when: {rep.when}"]
        extras_list = []
        for idx, rec in enumerate(_ACTIVE_PAGES, 1):
            page = rec["page"]
            label = rec["label"]
            try:
                if not page.is_closed():
                    shot = out_dir / f"{label}-{idx}.png"
                    page.screenshot(path=str(shot), full_page=True)
                    b64 = base64.b64encode(shot.read_bytes()).decode("ascii")
                    try:
                        from pytest_html import extras
                        extras_list.append(extras.png(b64, name=f"截图 {label}#{idx}"))
                    except Exception:
                        pass
                    meta_lines.append(f"url({label}#{idx}): {page.url}")
            except Exception as exc:  # 截图失败不能掩盖原始失败
                meta_lines.append(f"screenshot-error({label}#{idx}): {exc}")
            logs = rec["logs"]
            if logs:
                try:
                    log_file = out_dir / f"{label}-{idx}.log"
                    content = "\n".join(logs)
                    log_file.write_text(content, encoding="utf-8")
                    try:
                        from pytest_html import extras
                        extras_list.append(extras.text(content, name=f"浏览器日志 {label}#{idx}"))
                    except Exception:
                        pass
                except Exception:
                    pass
        try:
            (out_dir / "meta.txt").write_text("\n".join(meta_lines) + "\n", encoding="utf-8")
        except Exception:
            pass
        if extras_list:
            rep.extras = list(getattr(rep, "extras", []) or []) + extras_list
    except Exception:
        pass


def pytest_configure(config):
    # pytest-html 报告头元数据（pytest-metadata 提供 _metadata 字典）
    try:
        metadata = getattr(config, "_metadata", None)
        if isinstance(metadata, dict):
            metadata["被测服务"] = BASE_URL
            metadata["浏览器"] = "chromium (Playwright)"
            metadata["Python"] = platform.python_version()
            metadata["平台"] = platform.platform()
            metadata["运行时间"] = time.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass


def pytest_sessionfinish(session, exitstatus):
    # 仅 controller 进程写汇总；xdist worker 不写，避免并发覆盖
    if hasattr(session.config, "workerinput"):
        return
    try:
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        stats = getattr(reporter, "stats", {}) or {}
        counts = {k: len(stats.get(k, [])) for k in
                  ("passed", "failed", "error", "skipped", "xfailed", "xpassed", "rerun")}
        summary = {
            "exitstatus": int(exitstatus),
            "startedAt": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(_SESSION_STARTED)),
            "durationSeconds": round(time.time() - _SESSION_STARTED, 2),
            "baseUrl": BASE_URL,
            "workers": getattr(session.config.option, "numprocesses", 0) or 1,
            **counts,
        }
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        (REPORTS_DIR / "run-summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
