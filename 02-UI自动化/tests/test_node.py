import uuid

import pytest

from pages.backend import NodePage

from utils import queries as Q
from utils.seed import cleanup_node_by_code

def test_node_create_search_edit_delete(admin_page):
    code = f"PWN{uuid.uuid4().hex[:6].upper()}"
    name = f"PW节点-{uuid.uuid4().hex[:6]}"
    new_name = name + "-改"
    try:
        np = NodePage(admin_page).open()
        np.add(code, name, node_type="transit", location="PW测试位置",
               contact="PW联系人", phone="13800000009", sort_order=7, remark="PW冒烟节点")
        row = Q.node_by_code(code)
        assert row and row["node_name"] == name and row["node_type"] == "transit", \
            f"节点未落库: {row}"
        assert row["sort_order"] == 7 and row["remark"] == "PW冒烟节点", \
            f"节点排序/备注落库不符: {row}"

        np.edit(name, new_name=new_name, new_location="PW新位置")
        row2 = Q.node_name_location_by_code(code)
        assert row2["node_name"] == new_name and row2["location"] == "PW新位置", \
            f"编辑未落库: {row2}"
        np.expect_row_visible(new_name)

        np.delete(new_name)
        assert Q.node_id_by_code(code) is None, \
            "删除后节点仍存在"
    finally:
        cleanup_node_by_code(code)

def test_node_contact_persisted(admin_page):
    code = f"PWC{uuid.uuid4().hex[:6].upper()}"
    name = f"PW联系人节点-{uuid.uuid4().hex[:6]}"
    try:
        np = NodePage(admin_page).open()
        np.add(code, name, node_type="transit", location="PW测试位置",
               contact="PW联系人", phone="13800000009", sort_order=9, remark="PW联系人用例")
        row = Q.node_contact_person_contact_phone_by_code(code)
        assert row, "节点未落库"
        assert row["contact_person"] == "PW联系人" and row["contact_phone"] == "13800000009", \
            f"节点联系人/联系电话未落库: {row}"
        np.expect_row_visible(name)
    finally:
        cleanup_node_by_code(code)

def test_node_search_and_filter_work(admin_page):
    code = f"PWS{uuid.uuid4().hex[:6].upper()}"
    name = f"PW搜索节点-{uuid.uuid4().hex[:6]}"
    try:
        np = NodePage(admin_page).open()
        np.add(code, name, node_type="transit", location="PW搜索位置",
               sort_order=11, remark="PW搜索用例")
        np.filter_type("customs")
        np.expect_row_absent(name)
        np.filter_type("")
        np.search("PT_NO_SUCH_NODE_KEYWORD")
        np.expect_row_absent(name)
    finally:
        cleanup_node_by_code(code)

def test_node_duplicate_code_rejected(admin_page):
    existing = Q.first_node_code()
    assert existing, "缺少节点种子数据"
    code = existing["node_code"]
    name = f"PW重复节点-{uuid.uuid4().hex[:6]}"
    np = NodePage(admin_page).open()
    body = np.try_add_expect_reject(code, name)
    assert body.get("code") != 200 and "已存在" in (body.get("msg") or ""), \
        f"重复节点编码应被拒绝: {body}"
    np.expect_toast("已存在")
    np.close_modal()
    assert Q.count_node_by_name(name)["c"] == 0, \
        "重复编码仍写入了节点"

def test_node_delete_referenced_blocked(admin_page):
    node = Q.any_route_node()
    assert node, "缺少被路线引用的节点种子数据"
    np = NodePage(admin_page).open()
    body = np.delete(node["node_name"], expect_ok=False)
    assert body.get("code") != 200 and "引用" in (body.get("msg") or ""), \
        f"被路线引用的节点删除应被拦截: {body}"
    np.expect_row_visible(node["node_name"])
    assert Q.node_id_by_id(node['id']), "被引用节点被误删"
