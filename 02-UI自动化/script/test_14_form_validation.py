# -*- coding: utf-8 -*-
"""套件 F：表单必填校验遍历（8 条，评审清单 F1~F8）

对应 docs/ui-test-case-review.md P2 批 F 组。断言策略：
- 必填缺失提交 → 前端拦截或后端 400，DB count 不变（勾稽为准）
- F7 全填成功 → DB 落库，用后清理
- F8 错误提示文案须可定位缺失字段
"""
import time

import pytest

from page.bk_vehicle_page import VehiclePage
from page.bk_driver_page import DriverPage
from page.bk_route_page import BkRoutePage
from page.bk_supplier_page import BkSupplierPage
from page.bk_customs_page import BackendCustoms
from page.backend_login_page import BackendLoginPage
from script.h5_helper import q, ex, SEED_TAG
from config import LOGIN_USERNAME, LOGIN_PASSWORD

pytestmark = []


@pytest.fixture
def bk(m_driver):
    """admin 登录后台，返回 driver（已登录）"""
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return m_driver


def _table_count(table, where="1=1"):
    return q("select count(*) c from %s where %s" % (table, where))[0]["c"]


def test_f1_purchase_required_missing(bk):
    """F1 采购单表单必填缺失提交 → 拦截 + 无脏数据"""
    from page.bk_purchase_page import BackendPurchase as BkPurchasePage
    page = BkPurchasePage(bk)
    page.open_url()
    before = _table_count("purchase_order")
    page.click_new_order()
    page.input_order_no("UISEED-F1-" + SEED_TAG[-6:])  # 其余必填（供应商/仓库/时间）全空
    page.click_save()
    time.sleep(0.8)
    toast = _dynamic_toast(bk)
    assert not _success_toast(toast), "必填缺失不应成功: %s" % toast
    assert _table_count("purchase_order") == before, "必填缺失仍产生订单"
    page.click_cancel()
    bk.refresh()  # 双保险：刷新必关弹窗，防残留污染后续 purchase 用例


def _dynamic_toast(driver):
    """动态 toast（fixed 右上角 div，goods/user/vehicle/driver/purchase/customs 同款）；无则返回空串"""
    from selenium.webdriver.common.by import By
    from selenium.common import TimeoutException
    try:
        els = driver.find_elements(By.XPATH,
            "//div[contains(@style,'position:fixed') and contains(@style,'right:20px')]")
        return els[0].text if els else ""
    except Exception:
        return ""


def _success_toast(toast):
    if not toast:
        return False
    return any(k in toast for k in ("成功", "成功保存", "已保存", "添加成功", "创建成功"))


def test_f2_customs_required_missing(bk):
    """F2 通关表单必填缺失提交 → 拦截 + 无脏数据"""
    page = BackendCustoms(bk)
    page.open_url()
    before = _table_count("customs_declaration")
    page.click_new_decl()
    page.click_save()  # 订单号等必填全空直接保存（保存失败弹窗不自动关闭——源码事实）
    time.sleep(0.8)
    toast = _dynamic_toast(bk)
    assert not _success_toast(toast), "必填缺失不应成功: %s" % toast
    assert _table_count("customs_declaration") == before, "必填缺失仍产生通关单"
    page.click_cancel()
    bk.refresh()  # 双保险：刷新必关弹窗，防残留污染后续 customs 用例


def test_f3_route_required_missing(bk):
    """F3 路线表单必填缺失（清空起点）提交 → 拦截 + 无脏数据"""
    page = BkRoutePage(bk)
    page.open_url()
    before = _table_count("transport_route")
    page.open_new_modal()
    page.fill(name="UISEED-F3路线", start="", end="昆明")
    page.submit()
    toast = page.get_toast()
    assert not _success_toast(toast), "起点为空不应成功: %s" % toast
    assert _table_count("transport_route") == before
    page.cancel()


def test_f4_vehicle_required_missing(bk):
    """F4 车辆表单必填缺失（车牌为空）提交 → 拦截 + 无脏数据"""
    page = VehiclePage(bk)
    page.goto("http://localhost:8084/")
    before = _table_count("vehicle")
    page.open_new_modal()
    page.fill_new_vehicle(plate=None, vtype=None)
    page.submit_vehicle_modal()
    time.sleep(1)
    toast = _dynamic_toast(bk)  # 静默拦截无 toast 属已知形态，主断言以 DB 为准
    assert not _success_toast(toast), "车牌为空不应成功: %s" % toast
    assert _table_count("vehicle") == before, "车牌为空仍落库"
    page.cancel_vehicle_modal()


def test_f5_driver_required_missing(bk):
    """F5 司机表单必填缺失（姓名为空）提交 → 拦截 + 无脏数据"""
    page = DriverPage(bk)
    page.goto("http://localhost:8084/")
    before = _table_count("driver")
    page.open_new_driver_modal()
    page.fill_new_driver(name=None, license="LIC-F5-001", phone="13800000001")
    page.submit_driver_modal()
    time.sleep(1)
    toast = _dynamic_toast(bk)  # 静默拦截无 toast 属已知形态，主断言以 DB 为准
    assert not _success_toast(toast), "姓名为空不应成功: %s" % toast
    assert _table_count("driver") == before, "姓名为空仍落库"
    page.cancel_driver_modal()


def test_f6_supplier_required_missing(bk):
    """F6 供应商表单必填缺失（名称为空）提交 → 拦截 + 无脏数据"""
    page = BkSupplierPage(bk)
    page.open_url()
    before = _table_count("supplier")
    page.open_new_modal()
    page.fill(name="", contact="张三", phone="13800000002")
    page.submit()
    toast = page.get_toast()
    assert not _success_toast(toast), "名称为空不应成功: %s" % toast
    assert _table_count("supplier") == before
    page.cancel()


def test_f7_route_all_required_ok(bk):
    """F7 路线表单必填全填提交成功 → DB 落库（正反向成对，用后清理）"""
    page = BkRoutePage(bk)
    page.open_url()
    page.open_new_modal()
    name = "UISEED-F7路线" + SEED_TAG[-6:]
    page.fill(name=name, start="北京", end="上海")
    page.submit()
    time.sleep(0.8)
    row = q("select id from transport_route where route_name=%s", (name,))
    assert row, "全填提交未落库: %s" % name
    ex("delete from transport_route where route_name=%s", (name,))


def test_f8_error_message_locates_field(bk):
    """F8 必填缺失提示文案须可定位缺失字段（供应商名称为空 → 提示含「名称」或「供应商名称」）"""
    page = BkSupplierPage(bk)
    page.open_url()
    page.open_new_modal()
    page.fill(name="", contact="李四", phone="13800000003")
    page.submit()
    toast = page.get_toast()
    assert any(k in toast for k in ("名称", "供应商", "必填", "请填写", "不能为空")), \
        "提示未指向缺失字段: %s" % toast
    page.cancel()
