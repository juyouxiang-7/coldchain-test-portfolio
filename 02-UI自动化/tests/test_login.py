import pytest

from config import (DRIVER_PASSWORD, DRIVER_USERNAME, LOGIN_PASSWORD,
                    LOGIN_USERNAME, SUPPLIER_PASSWORD, SUPPLIER_USERNAME)
from pages.backend import IndexPage, LoginPage
from pages.h5 import (H5CustomsPage, H5DriverPage, H5IndexPage, H5LoginPage,
                      H5SupplierPage)
from utils.seed import cleanup_customer, register_customer


@pytest.mark.smoke
def test_backend_login_success(anon_page):
    LoginPage(anon_page).login(LOGIN_USERNAME, LOGIN_PASSWORD)


def test_backend_logout_success(anon_page):
    # 不能用共享的 admin_page：退出会把 session 级 storage_state 的会话销毁，后面所有用例被踢回登录页
    index = LoginPage(anon_page).login(LOGIN_USERNAME, LOGIN_PASSWORD)
    index.expect_logged_in()
    index.logout()
    IndexPage(anon_page).open_expect_login_redirect()


def test_h5_customer_login_ok(h5_page):
    username, password = register_customer()
    try:
        H5LoginPage(h5_page).open().login_customer(username, password).expect_on("m/index.html")
        H5IndexPage(h5_page).expect_loaded()
    finally:
        cleanup_customer(username)


def test_h5_customer_login_wrong_password(h5_page):
    username, password = register_customer()
    try:
        login = H5LoginPage(h5_page).open()
        login.switch_role("客户")
        login.fill(username, password + "-wrong")
        login.submit()
        login.expect_toast("用户名或密码错误")
        login.expect_on("m/login.html")
    finally:
        cleanup_customer(username)


def test_h5_driver_login(h5_page):
    login = H5LoginPage(h5_page).open()
    login.login_staff("司机", DRIVER_USERNAME, DRIVER_PASSWORD, "driver.html")
    login.expect_on("m/driver.html")
    H5DriverPage(h5_page).expect_driver_loaded("张德胜")


def test_h5_supplier_and_customs_login(h5_pages):
    supplier_page = h5_pages()
    H5LoginPage(supplier_page).open().login_staff(
        "供应商", SUPPLIER_USERNAME, SUPPLIER_PASSWORD, "supplier.html").expect_on("m/supplier.html")
    H5SupplierPage(supplier_page).expect_loaded()

    customs_page = h5_pages()
    H5LoginPage(customs_page).open().login_staff(
        "通关", LOGIN_USERNAME, LOGIN_PASSWORD, "customs.html").expect_on("m/customs.html")
    H5CustomsPage(customs_page).expect_loaded()
