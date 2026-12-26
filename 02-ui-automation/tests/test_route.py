import uuid

from pages.backend import RoutePage

from utils import queries as Q
from utils.seed import cleanup_route_by_name

def test_route_create_relation_edit_delete(admin_page):
    name = f"PW路线-{uuid.uuid4().hex[:6]}"
    new_name = name + "-改"
    try:
        rp = RoutePage(admin_page).open()
        rp.create(name, start="PW起点", end="PW终点", distance=1200, duration=1800,
                  waypoints="PW途经1,PW途经2", remark="PW冒烟路线")
        row = Q.route_by_name(name)
        assert row and row["start_point"] == "PW起点" and row["end_point"] == "PW终点", \
            f"路线未落库: {row}"
        assert float(row["route_distance"]) == 1200 and row["expected_duration"] == 1800, \
            f"距离/时长落库不符: {row}"
        assert row["route_status"] == 1 and "PW途经1" in (row["waypoints"] or ""), \
            f"状态/途经点落库不符: {row}"
        assert row["remark"] == "PW冒烟路线", f"备注落库不符: {row}"
        rp.expect_row_visible(name)

        # 关联任务弹窗：新路线无任务引用；种子路线 1 应列出其任务
        overlay = rp.show_tasks(name)
        rp.expect_tasks_modal(overlay, name, "暂无任务引用此路线")
        rp.close_tasks(overlay)
        seed_route = Q.route1_name()
        overlay2 = rp.show_tasks(seed_route["route_name"])
        rp.expect_tasks_modal(overlay2, seed_route["route_name"])
        rp.close_tasks(overlay2)

        rp.edit(name, new_name=new_name, new_distance=1500, status_label="维护中")
        row2 = Q.route_brief(row['id'])
        assert row2["route_name"] == new_name and float(row2["route_distance"]) == 1500, \
            f"编辑未落库: {row2}"
        assert row2["route_status"] == 0, f"状态应改为维护中(0): {row2}"

        rp.delete(new_name)
        assert Q.route_id_by_id(row['id']) is None, \
            "删除后路线仍存在"
    finally:
        cleanup_route_by_name(name)
        cleanup_route_by_name(new_name)

def test_route_required_fields_and_duplicate_name(admin_page):
    existing = Q.route1_name()
    assert existing, "缺少路线种子数据"
    rp = RoutePage(admin_page).open()
    rp.submit_empty_expect_toast("请填写必填字段")

    body = rp.try_create_expect_reject(existing["route_name"], start="PW起点", end="PW终点",
                                       distance=100, duration=100)
    assert body.get("code") != 200 and "已存在" in (body.get("msg") or ""), \
        f"同名路线应被拒绝: {body}"
    rp.expect_toast("已存在")
    rp.close_modal()
    assert Q.count_route_by_name(existing['route_name'])["c"] == 1, "同名路线出现了重复记录"
