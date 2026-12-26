import uuid

from pages.backend import NoticePage

from utils import queries as Q
from utils.seed import (cleanup_notice_by_title, insert_pw_notice)

def test_notice_filter_and_mark_read(admin_page):
    title = f"PW告警-{uuid.uuid4().hex[:6]}"
    try:
        insert_pw_notice(990111, title, "PW冒烟告警内容", is_read=0)
        np = NoticePage(admin_page).open()
        np.expect_card(title)

        np.filter("未读")
        np.expect_card(title, True)
        np.filter("已读")
        np.expect_card(title, False)
        np.filter("全部")
        np.expect_card(title, True)

        np.mark_read(title)
        row = Q.notice_is_read_by_title(title)
        assert row and row["is_read"] == 1, f"标记已读未落库: {row}"

        np.filter("已读")
        np.expect_card(title, True)
        np.filter("未读")
        np.expect_card(title, False)
    finally:
        cleanup_notice_by_title(title)

def test_notice_exception_link_navigates(admin_page):
    title = f"PW告警跳转-{uuid.uuid4().hex[:6]}"
    exception_id = 990112
    try:
        insert_pw_notice(exception_id, title, "PW冒烟告警跳转内容", is_read=1)
        np = NoticePage(admin_page).open()
        np.expect_card(title)
        np.go_exception(title)
        np.expect_viewing_exception(exception_id)
    finally:
        cleanup_notice_by_title(title)
