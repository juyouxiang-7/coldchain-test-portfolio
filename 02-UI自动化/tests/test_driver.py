import uuid

from pages.backend import DriverPage

from utils import queries as Q
from utils.seed import cleanup_driver_by_license

def _phone():
    return "139" + f"{uuid.uuid4().int % 10**8:08d}"

def test_driver_create_search_edit_delete(admin_page):
    suffix = uuid.uuid4().hex[:6].upper()
    name = f"PW司机-{suffix}"
    license_no = f"PWDL{suffix}"
    new_name = name + "-改"
    try:
        dp = DriverPage(admin_page).open()
        dp.add(name, _phone(), license_no, license_type="B2", age=36, years=11)
        row = Q.driver_by_license_no(license_no)
        assert row and row["driver_name"] == name and row["license_type"] == "B2", \
            f"司机未落库: {row}"
        assert row["status"] == "active" and row["nationality"] == "中国", \
            f"默认状态/国籍不符: {row}"
        assert row["age"] == 36 and row["driving_years"] == 11, f"年龄/驾龄落库不符: {row}"

        dp.search(keyword=license_no)
        dp.expect_row_visible(name)
        dp.search(keyword="PW不存在司机ZZZ")
        dp.expect_row_absent(name)
        dp.reset()
        dp.expect_row_visible(name)

        dp.license_info(name, license_no)

        dp.edit(name, new_name=new_name, status_label="休息中")
        row2 = Q.driver_name_status_by_id(row['id'])
        assert row2["driver_name"] == new_name and row2["status"] == "rest", \
            f"编辑未落库: {row2}"

        dp.delete(new_name)
        assert Q.driver_id_by_id(row['id']) is None, "删除后司机仍存在"
    finally:
        cleanup_driver_by_license(license_no)

def test_driver_invalid_phone_blocked_locally(admin_page):
    suffix = uuid.uuid4().hex[:6].upper()
    license_no = f"PWDLB{suffix}"
    try:
        dp = DriverPage(admin_page).open()
        dp.try_add_invalid_phone(f"PW坏手机-{suffix}", "12345", license_no)
        dp.close_modal()
        assert Q.driver_id_by_license_no(license_no) is None, \
            "非法手机号仍被提交入库"
    finally:
        cleanup_driver_by_license(license_no)

def test_driver_duplicate_license_rejected(admin_page):
    suffix = uuid.uuid4().hex[:6].upper()
    license_no = f"PWDLC{suffix}"
    try:
        dp = DriverPage(admin_page).open()
        dp.add(f"PW司机A-{suffix}", _phone(), license_no)
        body = dp.try_add_expect_reject(f"PW司机B-{suffix}", _phone(), license_no)
        assert body.get("code") == 409 and "驾驶证号" in (body.get("msg") or ""), \
            f"重复驾驶证号应 409 拒绝: {body}"
        dp.expect_toast("驾驶证号")
        dp.close_modal()
        assert Q.count_driver_by_license_no(license_no)["c"] == 1, "重复驾驶证号产生了第二条司机"
    finally:
        cleanup_driver_by_license(license_no)
