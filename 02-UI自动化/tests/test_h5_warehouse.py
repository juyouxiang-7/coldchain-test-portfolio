import uuid

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.h5 import H5LoginPage, H5WarehousePage
from utils.seed import cleanup_task_cascade, insert_pw_task


def test_h5_warehouse_requires_staff_session(h5_page):
    H5WarehousePage(h5_page).open().expect_login_redirect()


def test_h5_warehouse_board_shows_tasks(h5_page):
    suffix = uuid.uuid4().hex[:6].upper()
    depart_no, depart_remark = f"PWT-WBD-{suffix}", f"PW看板待发-{suffix}"
    transit_no, transit_remark = f"PWT-WBT-{suffix}", f"PW看板在途-{suffix}"
    try:
        insert_pw_task(depart_no, cargo_type="PW看板货", task_status=0, remark=depart_remark)
        insert_pw_task(transit_no, cargo_type="PW在途货", task_status=1, remark=transit_remark)

        H5LoginPage(h5_page).open().login_staff(
            "通关", LOGIN_USERNAME, LOGIN_PASSWORD, "customs.html")
        board = H5WarehousePage(h5_page).open()
        board.expect_board()
        board.expect_task("PW看板货", tag_text="待出发")
        board.expect_task("PW在途货")
    finally:
        cleanup_task_cascade(depart_remark)
        cleanup_task_cascade(transit_remark)
