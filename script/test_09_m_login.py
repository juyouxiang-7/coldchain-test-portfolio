# -*- coding: utf-8 -*-
"""套件 A：H5 登录与角色分流（7 条，评审清单 A1~A7）

对应 docs/ui-test-case-review.md 套件 A；A7 注册产生 UI-SEED 客户账号，用完即删。
锁定纪律：A3 错误密码用一次性专用账号（不污染 driver1/supplier1/admin 计数），
且放套件最后执行。
"""
import time

import pytest

from page.m_login_page import MLoginPage, ROLE_HOME
from script.h5_helper import (DRIVER1, SUPPLIER1, CUSTOMS_ADMIN, register_customer,
                              cleanup_customer, q, ex)

# B 端无权限普通账号用于 A3（不占用 admin 锁定域）——注册一次性客户账号来试错
@pytest.fixture
def m_login(m_driver):
    page = MLoginPage(m_driver)
    page.open_url()
    return page


def test_a1_role_tabs(m_login):
    """A1 四角色 Tab 切换，表单区随角色切换：
    客户=登录/注册子 Tab；司机/供应商/通关=仅登录表单。

    BUG-152（2026-11-30 修复）后，「用实体 ID 自助开通」链接已从 H5 登录页下线，
    开通改由管理员在后台「用户管理」完成（原入口等于未鉴权即可改写司机口令的 P0 通道）。
    因此四角色断言统一为「无自助开通链接」——这条断言现在是防回归：谁把入口加回来就会红。
    """
    from selenium.webdriver.common.by import By
    SUBTABS = "//div[@class='tabs']//div[contains(@class,'tab') and (normalize-space(.)='登录' or normalize-space(.)='注册')]"
    REG_LINK = "//div[@class='card']//a[contains(@href,'/m/register.html')]"
    for tab, expect_subtab, expect_reg in [("客户", True, False), ("司机", False, False),
                                           ("供应商", False, False), ("通关", False, False)]:
        m_login.switch_role(tab)
        time.sleep(0.2)
        n_sub = len(m_login.findElements((By.XPATH, SUBTABS)))
        n_reg = len(m_login.findElements((By.XPATH, REG_LINK)))
        assert (n_sub > 0) == expect_subtab, "角色 %s：登录/注册子 Tab 可见性不符（%d 个）" % (tab, n_sub)
        assert (n_reg > 0) == expect_reg, "角色 %s：实体ID开通链接可见性不符（%d 个）" % (tab, n_reg)


def test_a2_customer_login_ok(m_login):
    """A2 客户角色登录成功 → 进下单页"""
    name, pwd, _ = register_customer()
    try:
        m_login.login_customer(name, pwd)
        assert "m/index.html" in m_login.driver.current_url
    finally:
        cleanup_customer(name)


def test_a3_customer_login_wrong_pwd(m_login):
    """A3 客户角色登录失败（错误密码）→ 错误提示，停留登录页（锁定纪律：一次性账号）"""
    name, pwd, _ = register_customer()
    try:
        m_login.switch_role("客户")
        m_login.fill(name, pwd + "-wrong")
        m_login.submit()
        toast = m_login.get_toast()
        assert "用户名或密码错误" in toast, "错误提示不符: %s" % toast
        assert "m/login.html" in m_login.driver.current_url, "登录失败后不应跳转"
    finally:
        cleanup_customer(name)


def test_a4_driver_login(m_login):
    """A4 司机角色登录 → 司机工作台，顶部显示司机姓名"""
    m_login.login_staff("司机", DRIVER1[0], DRIVER1[1], ROLE_HOME["driver"])
    assert "m/driver.html" in m_login.driver.current_url
    # 姓名（张德胜）出现在导航栏
    from selenium.webdriver.common.by import By
    body = m_login.driver.find_element(By.TAG_NAME, "body").text
    assert "张德胜" in body, "工作台未显示司机姓名"


def test_a5_supplier_login(m_login):
    """A5 供应商角色登录 → 供应商工作台"""
    m_login.login_staff("供应商", SUPPLIER1[0], SUPPLIER1[1], ROLE_HOME["supplier"])
    assert "m/supplier.html" in m_login.driver.current_url


def test_a6_customs_login(m_login):
    """A6 通关角色登录 → 通关页"""
    m_login.login_staff("通关", CUSTOMS_ADMIN[0], CUSTOMS_ADMIN[1], ROLE_HOME["customs"])
    assert "m/customs.html" in m_login.driver.current_url


def test_a7_register_then_login(m_login):
    """A7 注册新账号并登录 → 进下单页"""
    stamp = str(int(time.time() * 1000) % 100000000)
    name, pwd = "uiseedA7%s" % stamp, "uiseed123"
    try:
        m_login.register_customer(name, pwd, "A7种子")
        m_login.fill(name, pwd)
        m_login.submit()
        m_login.wait_redirect("m/index.html")
        # DB 勾稽：客户确实落库
        rows = q("select id from customer where username=%s", (name,))
        assert rows, "注册客户未落库"
    finally:
        ex("delete from purchase_order_item where order_no in (select order_no from "
           "purchase_order where customer_id=(select id from customer where username=%s))", (name,))
        ex("delete from purchase_order where customer_id=(select id from customer where username=%s)", (name,))
        ex("delete from customer where username=%s", (name,))
