import uuid

from playwright.sync_api import expect

from config import DRIVER_PASSWORD, DRIVER_USERNAME
from pages.api import ApiSession
from pages.h5 import H5DriverPage, H5LoginPage

from utils import queries as Q
from utils.seed import (cleanup_task_cascade, insert_pw_driver_message,
                        insert_pw_task)
from utils import seed as S

def _driver1_id():
    return Q.driver_id_by_username(DRIVER_USERNAME)["id"]

def _seed_driver_task(task_no, remark, cargo_type="PW冒烟货", task_status=0,
                      require_temp=4.0, driver_id=None):
    insert_pw_task(task_no, cargo_type=cargo_type, task_status=task_status,
                   remark=remark, require_temp=require_temp)
    S.update_task_driver_id_by_no(driver_id or _driver1_id(), task_no)
    return Q.task_id_by_no(task_no)["id"]

def _login_driver(page):
    H5LoginPage(page).open().login_staff("司机", DRIVER_USERNAME, DRIVER_PASSWORD,
                                         "driver.html")
    return H5DriverPage(page)

def test_h5_driver_exception_report_ui(h5_page):
    """A：司机端异常上报 UI —— 空描述前端拦截；选类型+描述提交落库未处理异常"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-EXU-{suffix}"
    remark = f"PW-H5EXU-{suffix}"
    desc = f"PW冒烟-冷链车门封条破损-{suffix}"
    try:
        tid = _seed_driver_task(task_no, remark)
        drv = _login_driver(h5_page)

        drv.submit_exception_without_desc(task_no)
        assert Q.count_exception_by_task_id(tid)["c"] == 0, "空描述不应生成异常单"

        drv.submit_exception(task_no, desc, exc_type="通关异常")
        row = Q.latest_exception_with_task(tid)
        assert row, "司机端异常上报未落库"
        assert row["t"] == "通关异常", f"异常类型应为所选通关异常: {row}"
        assert row["d"] == desc, f"异常描述落库不符: {row}"
        assert row["hs"] == 0, f"新上报异常应为未处理(0): {row}"
        assert row["tid"] == tid, f"异常应挂到任务主键: {row}"
    finally:
        cleanup_task_cascade(remark)

def test_driver_exception_api_validation_and_scope():
    """A：异常上报接口契约 —— 类型枚举/描述非空/任务归属校验，合法上报落库"""
    suffix = uuid.uuid4().hex[:8].upper()
    own_no, own_remark = f"PWT-EXA-{suffix}", f"PW-H5EXA-{suffix}"
    other_no, other_remark = f"PWT-EXB-{suffix}", f"PW-H5EXB-{suffix}"
    try:
        own_tid = _seed_driver_task(own_no, own_remark)
        other_driver = Q.driver_id_by_id_first(_driver1_id())
        assert other_driver, "缺少其它司机用于越权校验"
        other_tid = _seed_driver_task(other_no, other_remark,
                                      driver_id=other_driver["id"])
        api = ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)

        r = api.post("/m/driver/exception",
                     {"taskId": own_tid, "exceptionType": "非法类型", "exceptionDesc": "x"})
        assert r.code == 400 and "异常类型" in r.msg, f"非法类型应 400: {r}"

        for bad_desc in ("", "   "):
            r = api.post("/m/driver/exception",
                         {"taskId": own_tid, "exceptionType": "延时", "exceptionDesc": bad_desc})
            assert r.code == 400 and "异常描述" in r.msg, f"空描述应 400: {r}"

        r = api.post("/m/driver/exception", {"exceptionType": "延时", "exceptionDesc": "x"})
        assert r.code == 400 and "任务ID" in r.msg, f"缺任务ID应 400: {r}"

        r = api.post("/m/driver/exception",
                     {"taskId": 99999999, "exceptionType": "延时", "exceptionDesc": "x"})
        assert r.code == 404 and "任务不存在" in r.msg, f"不存在任务应 404: {r}"

        r = api.post("/m/driver/exception",
                     {"taskId": other_tid, "exceptionType": "延时", "exceptionDesc": "x"})
        assert r.code == 403 and "无权" in r.msg, f"他人任务应 403: {r}"

        assert Q.count_exceptions_by_tasks(own_tid, other_tid)["c"] == 0, "非法请求不应产生异常单"

        r = api.post("/m/driver/exception",
                     {"taskId": own_tid, "exceptionType": "延时",
                      "exceptionDesc": "PW冒烟-道路拥堵延时"})
        assert r.code == 200 and "异常上报成功" in r.msg, f"合法异常上报失败: {r}"
        eid = r.data.get("exceptionId")
        assert eid, f"响应缺少 exceptionId: {r}"
        row = Q.exception_by_id(eid)
        assert row and row["tid"] == own_tid and row["t"] == "延时" \
            and row["d"] == "PW冒烟-道路拥堵延时" and row["hs"] == 0, \
            f"异常落库字段不符: {row}"
    finally:
        cleanup_task_cascade(own_remark)
        cleanup_task_cascade(other_remark)

def test_h5_driver_message_center_unread_and_jump(h5_page):
    """B：消息中心 —— 未读角标=DB 未读数；打开即全部已读；点消息跳对应任务详情"""
    suffix = uuid.uuid4().hex[:8].upper()
    task_no = f"PWT-MSG-{suffix}"
    remark = f"PW-H5MSG-{suffix}"
    title = f"PW消息-{suffix}"
    content = f"PW冒烟-任务异常待确认-{suffix}"
    did = _driver1_id()
    pre_unread = [r["id"] for r in Q.unread_message_ids(did)]
    msg_id = None
    try:
        tid = _seed_driver_task(task_no, remark)
        msg_id = insert_pw_driver_message(did, tid, title, content=content, is_read=0)
        expected = len(pre_unread) + 1

        drv = _login_driver(h5_page)
        drv.expect_badge(expected)

        api = ApiSession().login_h5("driver", DRIVER_USERNAME, DRIVER_PASSWORD)
        cnt = api.get("/m/driver/messages/unread-count")
        assert cnt.code == 200 and cnt.data["count"] == expected, \
            f"未读数接口与 DB 不符（期望 {expected}）: {cnt}"
        msgs = api.get("/m/driver/messages")
        assert msgs.code == 200 and any(
            m["id"] == msg_id and m["title"] == title and m["isRead"] == 0
            for m in msgs.data), f"消息列表缺少新建未读消息: {msgs}"

        drv.open_messages()
        drv.expect_message(title, content=content)
        drv.expect_badge(0)
        row = Q.message_is_read_by_id(msg_id)
        assert row["r"] == 1, f"打开消息中心后消息应已读: {row}"
        left = Q.count_unread_messages(did)["c"]
        assert left == 0, f"打开消息中心后应无未读残留: {left}"

        drv.open_message_task(title, task_id=tid)
        drv.expect_exception_form_visible()
        drv.expect_messages_closed()
    finally:
        cleanup_task_cascade(remark)
        if msg_id:
            S.delete_message_by_id(msg_id)
        for i in pre_unread:
            S.update_message_read_flag(0, i)
