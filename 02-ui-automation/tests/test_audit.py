import uuid
from datetime import date, timedelta

from pages.backend import AuditPage
from utils.seed import (cleanup_audit_by_operator, insert_pw_audit_at,
                        insert_pw_audit_rows)


def test_audit_filter_and_pagination(admin_page):
    operator = f"PW审计员{uuid.uuid4().hex[:4]}"
    try:
        insert_pw_audit_rows(operator, n=25, endpoint="/pw/probe")
        ap = AuditPage(admin_page).open()
        ap.filter(operator=operator)
        ap.expect_rows(20)
        ap.expect_info("共 25 条", "第 1 / 2 页")
        ap.expect_prev_disabled()
        ap.expect_next_enabled()
        texts = ap.row_texts()
        assert len(texts) == 20 and all(operator in t for t in texts), "筛选结果混入其他操作人"
        assert any("/pw/probe" in t for t in texts), "端点筛选结果不含目标端点"

        ap.click_next()
        ap.expect_rows(5)
        ap.expect_info("第 2 / 2 页")
        ap.expect_next_disabled()
        ap.expect_prev_enabled()

        ap.click_prev()
        ap.expect_rows(20)
        ap.expect_info("第 1 / 2 页")

        ap.change_page_size(50)
        ap.expect_rows(25)
        ap.expect_info("共 25 条", "第 1 / 1 页")
        ap.expect_next_disabled()
    finally:
        cleanup_audit_by_operator(operator)


def test_audit_endpoint_filter(admin_page):
    operator = f"PW审计端点{uuid.uuid4().hex[:4]}"
    try:
        insert_pw_audit_rows(operator, n=3, endpoint="/pw/alpha")
        insert_pw_audit_rows(operator, n=2, endpoint="/pw/beta")
        ap = AuditPage(admin_page).open()
        ap.filter(operator=operator, endpoint="/pw/alpha")
        ap.expect_rows(3)
        ap.expect_info("共 3 条")
        texts = ap.row_texts()
        assert all("/pw/alpha" in t for t in texts), f"端点模糊筛选失效: {texts}"
    finally:
        cleanup_audit_by_operator(operator)


def test_audit_time_range_inclusive_boundaries(admin_page):
    """start=end=昨日：命中 00:00:00 / 12:00:00 / 23:59:59，排除前日 23:59:59 与今日 00:00:00"""
    operator = f"PW审计时间{uuid.uuid4().hex[:4]}"
    d = date.today() - timedelta(days=1)
    seeds = [
        (d - timedelta(days=1), "23:59:59", "/pw/out-before"),
        (d, "00:00:00", "/pw/head"),
        (d, "12:00:00", "/pw/mid"),
        (d, "23:59:59", "/pw/tail"),
        (d + timedelta(days=1), "00:00:00", "/pw/out-after"),
    ]
    try:
        for day, hm, endpoint in seeds:
            insert_pw_audit_at(operator, endpoint, f"{day.isoformat()} {hm}")
        ap = AuditPage(admin_page).open()
        ap.filter(operator=operator, start=d.isoformat(), end=d.isoformat())
        ap.expect_rows(3)
        ap.expect_info("共 3 条")
        texts = ap.row_texts()
        for tag in ("/pw/head", "/pw/mid", "/pw/tail"):
            assert any(tag in t for t in texts), f"单日窗口内记录遗漏 {tag}: {texts}"
        for tag in ("/pw/out-before", "/pw/out-after"):
            assert not any(tag in t for t in texts), f"单日窗口外记录被计入 {tag}: {texts}"
    finally:
        cleanup_audit_by_operator(operator)


def test_audit_empty_state(admin_page):
    """检索无结果 → 显示「暂无审计记录」空态且页面骨架仍在（不白屏/不报错）"""
    operator = f"PW无结果{uuid.uuid4().hex[:6]}"
    ap = AuditPage(admin_page).open()
    body = ap.filter(operator=operator)
    assert body.get("code") == 200, f"空结果查询不应报错: {body}"
    ap.expect_empty_state()
