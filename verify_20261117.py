"""2026-11-17 手测 6 问题修复验证：自动化跑通 + 关键步骤截图存档到 img/verify_20261117/"""
import os
import time

import pytest
from selenium.webdriver.common.by import By

BASE = "http://localhost:8084"
OUT = r"D:\py_all_project\coldchain\img\verify_20261117"


@pytest.fixture
def drv(get_driver):
    os.makedirs(OUT, exist_ok=True)
    from page.backend_login_page import BackendLoginPage
    lg = BackendLoginPage(get_driver)
    lg.open_url()
    lg.login("admin", "123456")
    return get_driver


def shot(drv, name):
    drv.save_screenshot(os.path.join(OUT, name + ".png"))


def data_rows(drv):
    """tbody 数据行（排除空态行）。Chrome 156 对谓词内元素名测试的复杂 xpath
    报 invalid locator，故取全行后代码内过滤。"""
    rows = drv.find_elements(By.XPATH, "//tbody/tr")
    return [r for r in rows if "暂无" not in (r.text or "")]


def test_1_nationality_inline_switch(drv):
    """问题1：国籍选「其他」→ 下拉原地变输入框（无并排双控件）"""
    drv.get(BASE + "/driver.html")
    time.sleep(1.5)
    drv.find_element("xpath", "//tr[td[contains(.,'测试司机')]]//button[contains(@onclick,'editDriver')]").click()
    time.sleep(2)
    sel = drv.find_element("id", "modalNationalitySelect")
    from selenium.webdriver.support.ui import Select
    Select(sel).select_by_value("__other__")
    time.sleep(0.5)
    wrap_visible = drv.execute_script("return document.getElementById('natCustomWrap').style.display")
    sel_visible = drv.execute_script("return document.getElementById('modalNationalitySelect').style.display")
    drv.find_element("id", "modalNationalityCustom").send_keys("美国")
    time.sleep(0.3)
    shot(drv, "1_nationality_input_mode")
    assert wrap_visible == "block" and sel_visible == "none", \
        f"选其他后应 select 隐藏/输入框显示，实际 select={sel_visible} wrap={wrap_visible}"
    drv.execute_script("backToNationalitySelect()")
    time.sleep(0.3)
    sel_visible2 = drv.execute_script("return document.getElementById('modalNationalitySelect').style.display")
    assert sel_visible2 == "block", "返回列表后 select 应重新显示"
    drv.execute_script("closeModal()")


def test_2_nav_node_entry_every_page(drv):
    """问题2：各后台页面侧边栏均有「物流节点」入口；node 页可正常渲染"""
    missing = []
    for page in ["index.html", "task.html", "route.html", "vehicle.html", "driver.html",
                 "warehouse.html", "goods.html", "supplier.html", "purchase.html",
                 "customs.html", "temperature.html", "trace.html", "user.html", "role.html"]:
        drv.get(BASE + "/" + page)
        time.sleep(1.2)
        if len(drv.find_elements(By.XPATH, "//a[@href='node.html']")) == 0:
            missing.append(page)
    assert not missing, f"以下页面缺物流节点导航: {missing}"
    drv.get(BASE + "/node.html")
    time.sleep(1.5)
    rows = len(drv.find_elements(By.XPATH, "//tbody[@id='nodeTableBody']/tr"))
    shot(drv, "2_node_page")
    assert rows >= 10, f"节点页应渲染 14 条左右，实际 {rows}"


def test_3_task_search_query_triggered(drv):
    """问题3：任务搜索输入不触发过滤，点查询才触发"""
    drv.get(BASE + "/task.html")
    time.sleep(2)
    inp = drv.find_element(By.CSS_SELECTOR, ".filter-bar input")
    inp.send_keys("不存在的任务XYZ")
    time.sleep(0.8)
    rows_before = len(data_rows(drv))
    drv.find_element("xpath", "//button[contains(., '查询')]").click()
    time.sleep(0.8)
    rows_after = len(data_rows(drv))
    shot(drv, "3_task_search_after_click")
    assert rows_before > 0, "输入但未点查询时列表不应被过滤"
    assert rows_after == 0, "点查询后应过滤为空（搜不到 XYZ）"


def test_4_purchase_search_query_triggered(drv):
    """问题4：采购单搜索同款——输入不触发，点查询才触发"""
    drv.get(BASE + "/purchase.html")
    time.sleep(2)
    inp = drv.find_element(By.CSS_SELECTOR, ".filter-bar input")
    inp.send_keys("不存在的订单XYZ")
    time.sleep(0.8)
    rows_before = len(data_rows(drv))
    drv.find_element("xpath", "//button[contains(., '查询')]").click()
    time.sleep(0.8)
    rows_after = len(data_rows(drv))
    shot(drv, "4_purchase_search_after_click")
    assert rows_before > 0 and rows_after == 0, \
        f"点查询前 {rows_before} 行 / 点查询后 {rows_after} 行，应为 前>0 后=0"


def test_5_route_linked_tasks(drv):
    """问题5：路线页显示关联任务列，点击弹明细"""
    drv.get(BASE + "/route.html")
    time.sleep(2)
    clickable = drv.find_elements(By.XPATH, "//td/a[contains(text(), '个')]")
    shot(drv, "5_route_task_column")
    assert clickable, "路线页应有关联任务链接列"
    clickable[0].click()
    time.sleep(1)
    shot(drv, "5_route_tasks_dialog")
    drv.execute_script("const o=document.querySelector('div[style*=fixed]'); if(o) o.remove()")


def test_6_vehicle_edit_fills(drv):
    """问题6：编辑车辆弹窗回填完整（BUG-61 解包验证）"""
    drv.get(BASE + "/vehicle.html")
    time.sleep(2)
    drv.find_element("xpath", "//tbody/tr[1]//button[contains(@onclick,'editVehicle')]").click()
    time.sleep(1.5)
    plate = drv.find_element("id", "modalPlateNo").get_attribute("value")
    vtype = drv.find_element("id", "modalVehicleType").get_attribute("value")
    shot(drv, "6_vehicle_edit_filled")
    assert plate and vtype, f"编辑弹窗应回填，实际 车牌={plate!r} 车型={vtype!r}"
    drv.execute_script("closeModal()")


def test_7_no_cache_header(drv):
    """治本验证：静态页响应带 no-cache，浏览器不再读旧缓存"""
    import http.cookiejar as cj
    import json as json_mod
    import urllib.request as req
    jar = cj.CookieJar()
    op = req.build_opener(req.HTTPCookieProcessor(jar))
    r = req.Request(BASE + "/api/login",
                    data=json_mod.dumps({"username": "admin", "password": "123456"}).encode(),
                    method="POST", headers={"Content-Type": "application/json"})
    op.open(r, timeout=8)
    r2 = op.open(BASE + "/vehicle.html", timeout=8)
    cache_hdr = r2.headers.get("Cache-Control", "")
    assert "no-cache" in cache_hdr, f"静态页应带 Cache-Control: no-cache，实际: {cache_hdr!r}"
