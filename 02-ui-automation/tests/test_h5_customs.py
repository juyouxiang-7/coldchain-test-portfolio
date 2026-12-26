import uuid

import pytest
from playwright.sync_api import expect

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.h5 import H5CustomsPage, H5LoginPage

from utils import queries as Q
from utils.seed import (cleanup_declaration_by_no, cleanup_order,
                        insert_pw_declaration, insert_pw_order)

def _login_customs(h5_page):
    H5LoginPage(h5_page).open().login_staff(
        "通关", LOGIN_USERNAME, LOGIN_PASSWORD, "customs.html")
    return H5CustomsPage(h5_page).expect_loaded()

def _seed_declaration(prefix, status=0):
    suffix = uuid.uuid4().hex[:8].upper()
    order_no = f"PWC-{prefix}-{suffix}"
    decl_no = f"CNPW{suffix}"
    insert_pw_order(order_no, order_status=0, payment_status=0, remark="PW冒烟-通关")
    insert_pw_declaration(order_no, decl_no, customs_status=status)
    return order_no, decl_no

def test_h5_customs_filter_and_advance_to_release(h5_page):
    order_no, decl_no = _seed_declaration("ADV")
    try:
        cus = _login_customs(h5_page)
        expect(cus.card(decl_no)).to_be_visible()

        # 待报关(0) 不应出现在「放行」筛选，切回「待报关」可见
        cus.filter("放行")
        expect(cus.card(decl_no)).to_have_count(0)
        cus.filter("待报关")
        expect(cus.card(decl_no)).to_be_visible()

        cus.advance(decl_no, "开始报关")
        assert Q.declaration_customs_status_by_no(decl_no)["s"] == 1, "开始报关后状态应为 1(报关中)"
        # 仍在「待报关」筛选下，状态推进后卡片会被过滤掉；切回「全部」再断言新状态
        cus.filter("全部")
        cus.expect_action_button(decl_no, "放行")

        cus.advance(decl_no, "放行")
        assert Q.declaration_customs_status_by_no(decl_no)["s"] == 2, "放行后状态应为 2(放行)"
        cus.expect_card_contains(decl_no, "放行")
    finally:
        cleanup_declaration_by_no(decl_no)
        cleanup_order(order_no)

def test_h5_customs_reject_to_rejected(h5_page):
    order_no, decl_no = _seed_declaration("REJ")
    reason = "PW冒烟-单证不符"
    try:
        cus = _login_customs(h5_page)
        expect(cus.card(decl_no)).to_be_visible()
        cus.reject(decl_no, reason)
        row = Q.declaration_customs_status_reject_reason_by_no(decl_no)
        assert row and row["s"] == 3, f"驳回后状态应为 3(报关受阻): {row}"
        assert row["r"] == reason, f"驳回原因未落库: {row}"
        cus.expect_card_contains(decl_no, reason)
    finally:
        cleanup_declaration_by_no(decl_no)
        cleanup_order(order_no)

def test_h5_customs_reopen_to_pending(h5_page):
    order_no, decl_no = _seed_declaration("REO", status=3)
    try:
        cus = _login_customs(h5_page)
        expect(cus.card(decl_no)).to_be_visible()
        cus.reopen(decl_no)
        row = Q.declaration_customs_status_reject_reason_by_no(decl_no)
        assert row and row["s"] == 0, f"重新发起后状态应回到 0(待报关): {row}"
        assert not (row["r"] or ""), f"重新发起应清空驳回原因: {row}"
        cus.expect_action_button(decl_no, "开始报关")
    finally:
        cleanup_declaration_by_no(decl_no)
        cleanup_order(order_no)
