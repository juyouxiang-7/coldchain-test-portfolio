import uuid

from pages.h5 import H5DriverPage, H5LoginPage, H5RegisterStaffPage

from utils import queries as Q
from utils.seed import reset_driver_account

def _open_driver_account(admin_page, driver_id, username, password):
    reg = H5RegisterStaffPage(admin_page).open()
    reg.choose_role("司机")
    reg.submit(driver_id, username, password)
    return reg

def test_h5_register_driver_account_then_login(admin_page, h5_page):
    username = "pwdrv" + uuid.uuid4().hex[:8]
    password = "pwdrv123"
    driver_id = 2
    try:
        reg = _open_driver_account(admin_page, driver_id, username, password)
        reg.expect_toast("开通成功，去登录")
        reg.expect_login_redirect()

        row = Q.driver_account(driver_id)
        assert row and row["username"] == username and row["account_status"] == 1, \
            f"司机 H5 账号未落库: {row}"
        assert row["password"] and row["password"] != password, "司机密码不应明文存储"

        # 新开通账号可在 H5 司机端登录
        H5LoginPage(h5_page).open().login_staff("司机", username, password, "driver.html")
        H5DriverPage(h5_page).expect_driver_loaded("李国栋")
    finally:
        reset_driver_account(driver_id)

def test_h5_register_guards_unauthenticated_and_opened(admin_page, h5_page):
    username = "pwdrv" + uuid.uuid4().hex[:8]
    # 未登录管理端的 H5 会话：拒绝开通且提示未登录管理端
    reg = _open_driver_account(h5_page, 2, username, "pwdrv123")
    reg.expect_toast("未登录管理端")
    assert Q.driver2_username()["username"] in (None, ""), \
        "未登录管理端却开通了司机账号"

    # 已开通账号的司机（driver1）：拒绝重复开通，不覆盖原口令
    reg2 = _open_driver_account(admin_page, 1, username, "pwdrv123")
    reg2.expect_toast("该司机已开通账号")
    row = Q.driver1_username()
    assert row["username"] == "driver1", f"已开通账号被覆盖: {row}"
