import uuid
from decimal import Decimal

from config import SUPPLIER_PASSWORD, SUPPLIER_USERNAME
from pages.h5 import H5LoginPage, H5SupplierPage

from utils import queries as Q
from utils.seed import cleanup_order, insert_pw_order

def _db_summary(supplier_id):
    res = {"paid": [Decimal("0.00"), 0], "unpaid": [Decimal("0.00"), 0],
           "refunded": [Decimal("0.00"), 0]}
    for r in Q.supplier_payment_summary(supplier_id):
        key = "paid" if r["ps"] == 1 else ("refunded" if r["ps"] == 2 else "unpaid")
        res[key] = [Decimal(str(r["amt"])), int(r["c"])]
    return res

def _assert_summary_matches(text, s):
    for key, label in (("paid", "已收"), ("unpaid", "待收"), ("refunded", "退款")):
        amt, cnt = s[key]
        assert f"¥{amt:.2f}" in text, f"{label}金额应为 ¥{amt:.2f}: {text!r}"
        assert f"{label} {cnt} 单" in text, f"{label}单数应为 {cnt}: {text!r}"

def test_h5_supplier_summary_matches_db_and_refund_updates(h5_page):
    """D：供应商结算汇总 —— 已收/待收/退款金额与单数同 DB 一致，拒单退款后联动刷新"""
    suffix = uuid.uuid4().hex[:6].upper()
    order_no = f"PWS-SUM-{suffix}"
    sid = Q.supplier_id_by_username(SUPPLIER_USERNAME)["id"]
    try:
        insert_pw_order(order_no, supplier_id=sid, order_status=1, payment_status=1,
                        total_amount=12.34, remark="PW冒烟-结算汇总")
        expected = _db_summary(sid)
        assert expected["paid"][1] >= 1 and expected["paid"][0] >= Decimal("12.34"), \
            f"前置：新造已支付订单未计入: {expected}"

        H5LoginPage(h5_page).open().login_staff(
            "供应商", SUPPLIER_USERNAME, SUPPLIER_PASSWORD, "supplier.html")
        sup = H5SupplierPage(h5_page).expect_loaded()
        _assert_summary_matches(sup.summary_text(), expected)

        sup.switch_orders()
        sup.reject_order(order_no, "PW冒烟-结算汇总拒单")
        db = Q.order_state_long_by_no(order_no)
        assert db["os"] == 4 and db["ps"] == 2, f"拒单后订单/支付状态不符: {db}"

        after = _db_summary(sid)
        assert after["refunded"] == [expected["refunded"][0] + Decimal("12.34"),
                                     expected["refunded"][1] + 1], \
            f"退款聚合应 +12.34 且单数 +1: {expected['refunded']} -> {after['refunded']}"
        assert after["paid"] == [expected["paid"][0] - Decimal("12.34"),
                                 expected["paid"][1] - 1], \
            f"已收聚合应 -12.34 且单数 -1: {expected['paid']} -> {after['paid']}"
        # 等待拒单后的 loadSummary 刷新到新口径
        sup.expect_summary_contains(f"退款 {after['refunded'][1]} 单")
        _assert_summary_matches(sup.summary_text(), after)
    finally:
        cleanup_order(order_no)
