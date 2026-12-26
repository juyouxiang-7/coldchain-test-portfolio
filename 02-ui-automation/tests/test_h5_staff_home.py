import uuid

import pytest

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.h5 import H5LoginPage, H5StaffHomePage
from utils.seed import cleanup_customer, register_customer


def test_h5_staff_home_customer_sees_identity_without_redirect(h5_page):
    username, password = register_customer()
    try:
        H5LoginPage(h5_page).open().login_customer(username, password)
        home = H5StaffHomePage(h5_page).open()
        home.expect_identity("客户", "PW冒烟")
        home.expect_not_redirecting()
        home.expect_stays(500, "客户不应被自动跳转")

        home.logout()
        home.expect_login_redirect()
    finally:
        cleanup_customer(username)


def test_h5_staff_home_customs_auto_redirect_and_stay(h5_page):
    H5LoginPage(h5_page).open().login_staff(
        "通关", LOGIN_USERNAME, LOGIN_PASSWORD, "customs.html")
    home = H5StaffHomePage(h5_page).open()
    home.expect_identity("通关专员", "系统管理员")
    home.expect_redirecting()
    home.stay()
    home.expect_stays(3200, "点「留在此页」后仍被跳转")

    # 再次进入且不点留在此页：3 秒后自动回通关专属工作台
    home.open().expect_auto_redirect("customs.html")


def test_h5_staff_home_driver_redirects_to_driver_home(h5_page):
    from config import DRIVER_PASSWORD, DRIVER_USERNAME
    H5LoginPage(h5_page).open().login_staff(
        "司机", DRIVER_USERNAME, DRIVER_PASSWORD, "driver.html")
    H5StaffHomePage(h5_page).open().expect_auto_redirect("driver.html")
