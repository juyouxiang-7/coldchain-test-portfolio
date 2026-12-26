import uuid

import pytest
from playwright.sync_api import expect

from pages.backend import PurchasePage

from utils import queries as Q
from utils.seed import cleanup_order

@pytest.fixture
def purchase(admin_page):
    return PurchasePage(admin_page).open()

def test_create_order_search_delete(purchase):
    order_no = None
    try:
        order_no = purchase.create_order(remark="PW冒烟-新建")
        purchase.search(order_no)
        expect(purchase.row(order_no)).to_be_visible()
        assert purchase.row_count() == 1
        purchase.delete_order(order_no)
    finally:
        cleanup_order(order_no)

def test_update_remark(purchase):
    order_no = None
    try:
        order_no = purchase.create_order(remark="PW冒烟-改前")
        purchase.update_remark(order_no, "PW冒烟-改后")
        assert purchase.status_text(order_no) == "待确认"
        row = Q.order_remark_by_no(order_no)
        assert row and row["remark"] == "PW冒烟-改后", f"落库备注不符: {row}"
        purchase.delete_order(order_no)
    finally:
        cleanup_order(order_no)

def test_create_order_missing_required(purchase):
    order_no = f"PWMISS{uuid.uuid4().hex[:6].upper()}"
    purchase.submit_incomplete_order(order_no)
    assert Q.order_id_by_no(order_no) is None

def test_confirm_unpaid_order_rejected(purchase):
    """先款后货：未支付订单改「已确认」保存 → 被拒并提示原因，弹窗不关，UI 与落库状态不变"""
    order_no = None
    try:
        order_no = purchase.create_order(remark="PW未支付确认拒绝")
        body = purchase.update_status_expect_reject(order_no, "已确认")
        assert body.get("code") != 200 and "尚未支付" in (body.get("msg") or ""), \
            f"未支付订单确认应被拒并说明原因: {body}"
        purchase.expect_toast("尚未支付")
        # 失败分支弹窗不关闭，取消后关闭
        purchase.expect_modal_open()
        purchase.cancel_modal()

        row = Q.order_state_by_no(order_no)
        assert row and row["s"] == 0 and row["p"] == 0, \
            f"被拒后落库应保持待确认/未支付: {row}"
        assert purchase.status_text(order_no) == "待确认", "被拒后列表状态应仍为待确认"
    finally:
        cleanup_order(order_no)
