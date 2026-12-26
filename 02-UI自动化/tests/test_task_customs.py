import uuid

from playwright.sync_api import expect

from pages.backend import CustomsPage, TaskPage

from utils import queries as Q
from utils.seed import (cleanup_customs, cleanup_declaration_by_no, cleanup_order,
                        cleanup_task_by_remark, cleanup_task_cascade, insert_pw_declaration,
                        insert_pw_order)

SEED_ORDER_NO = "PO-20260515-001"

def test_create_task_search_delete(admin_page):
    remark = f"PW-TASK-{uuid.uuid4().hex[:8]}"
    try:
        task = TaskPage(admin_page).open()
        task.create_task(remark)
        row = Q.task_no_by_remark_latest(remark)
        assert row, "任务未落库"
        task_no = row["task_no"]
        task.search(task_no)
        expect(task.row(task_no)).to_be_visible()
        task.expect_data_row_count(1)
        task.delete_task(task_no)
    finally:
        cleanup_task_by_remark(remark)

def test_customs_create_search_delete(admin_page):
    order_no = SEED_ORDER_NO
    try:
        cleanup_customs(order_no)
        customs = CustomsPage(admin_page).open()
        customs.create(order_no, remark="PW冒烟-新增通关")
        customs.search(order_no)
        row = customs.row_by_order(order_no)
        expect(row).to_be_visible()
        decl_no = customs.declaration_no(row)
        assert decl_no.startswith("CN"), f"报关单号应以 CN 开头: {decl_no}"
        customs.delete_row(row)
        expect(customs.row_by_order(order_no)).to_have_count(0)
        assert Q.count_declaration_by_order_no(order_no)["c"] == 0
    finally:
        cleanup_customs(order_no)

def test_customs_status_advance(admin_page):
    order_no = SEED_ORDER_NO
    remark = f"PW-ADV-{uuid.uuid4().hex[:6]}"
    try:
        cleanup_customs(order_no)
        customs = CustomsPage(admin_page).open()
        customs.create(order_no, remark=remark)
        decl_row = Q.latest_declaration_no(order_no, remark)
        assert decl_row, "报关单未落库"
        decl_no = decl_row["declaration_no"]

        customs.search(order_no)
        expect(customs.row_by_decl(decl_no)).to_be_visible()
        customs.edit_status(decl_no, "报关中")
        customs.expect_status(decl_no, "报关中")
        db = Q.declaration_customs_status_by_no(decl_no)
        assert db and db["s"] == 1, f"DB 状态应为 1(报关中): {db}"
        customs.delete_row(customs.row_by_decl(decl_no))
        expect(customs.row_by_decl(decl_no)).to_have_count(0)
    finally:
        cleanup_customs(order_no)

def _create_decl(customs, remark):
    customs.create(SEED_ORDER_NO, remark=remark)
    row = Q.latest_declaration_no_as_n(SEED_ORDER_NO, remark)
    assert row, "报关单未落库"
    return row["n"]

def test_customs_jump_transition_rejected(admin_page):
    remark = f"PW-JUMP-{uuid.uuid4().hex[:6]}"
    try:
        cleanup_customs(SEED_ORDER_NO)
        customs = CustomsPage(admin_page).open()
        decl_no = _create_decl(customs, remark)
        customs.search(SEED_ORDER_NO)
        expect(customs.row_by_decl(decl_no)).to_be_visible()
        customs.try_edit_status(decl_no, "放行")
        expect(customs.toast).to_contain_text("非法流转")
        customs.cancel_edit()
        db = Q.declaration_customs_status_by_no(decl_no)
        assert db and db["s"] == 0, f"跳变被拒后状态应保持 0(待报关): {db}"
    finally:
        cleanup_customs(SEED_ORDER_NO)

def test_customs_rollback_rejected(admin_page):
    remark = f"PW-BACK-{uuid.uuid4().hex[:6]}"
    try:
        cleanup_customs(SEED_ORDER_NO)
        customs = CustomsPage(admin_page).open()
        decl_no = _create_decl(customs, remark)
        customs.search(SEED_ORDER_NO)
        expect(customs.row_by_decl(decl_no)).to_be_visible()
        customs.edit_status(decl_no, "报关中")
        customs.toast_gone()
        customs.try_edit_status(decl_no, "待报关")
        expect(customs.toast).to_contain_text("非法流转")
        customs.cancel_edit()
        db = Q.declaration_customs_status_by_no(decl_no)
        assert db and db["s"] == 1, f"回退被拒后状态应保持 1(报关中): {db}"
    finally:
        cleanup_customs(SEED_ORDER_NO)

def test_task_illegal_transition_rejected(admin_page):
    remark = f"PW-TASKBAD-{uuid.uuid4().hex[:8]}"
    try:
        task = TaskPage(admin_page).open()
        task.create_task(remark)
        row = Q.task_no_by_remark(remark)
        assert row, "任务未落库"
        task_no = row["task_no"]
        task.search(task_no)
        expect(task.row(task_no)).to_be_visible()
        task.try_change_status(task_no, "已完成")
        expect(task.toast).to_contain_text("非法状态流转")
        task.cancel_modal()
        db = Q.task_status_by_no(task_no)
        assert db and db["s"] == 0, f"非法流转被拒后状态应保持 0(待出发): {db}"
    finally:
        cleanup_task_cascade(remark)


CUSTOMS_STATUS_LABELS = {0: "待报关", 1: "报关中", 2: "放行", 3: "报关受阻"}

def test_customs_status_filter_consistent(admin_page):
    """报关状态筛选枚举四态：选中标签必须命中对应状态种子，且结果徽标无混态"""
    suffix = uuid.uuid4().hex[:6].upper()
    seeds = []
    try:
        for st in range(4):
            order_no = f"PWF-{suffix}-{st}"
            decl_no = f"CNPW{suffix}{st}"
            insert_pw_order(order_no, order_status=0, payment_status=0, remark="PW冒烟-筛选")
            insert_pw_declaration(order_no, decl_no, customs_status=st)
            seeds.append((st, order_no, decl_no))

        customs = CustomsPage(admin_page).open()
        for st, order_no, decl_no in seeds:
            label = CUSTOMS_STATUS_LABELS[st]
            customs.filter_status(label, keyword=decl_no)
            customs.expect_all_status_badges(decl_no, label)
    finally:
        for st, order_no, decl_no in seeds:
            cleanup_declaration_by_no(decl_no)
            cleanup_order(order_no)
