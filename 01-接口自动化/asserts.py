# -*- coding: utf-8 -*-
"""断言：HTTP jsonpath 断言 + 数据库断言（沿用 jkzdh 口径）。"""
import allure
import jsonpath
from send_request import send_jdbc_query
from utils.log_util import get_logger

log = get_logger("asserts")


@allure.step("3.http请求断言")
def http_assert(case, res):
    if not res.text:
        log.info("响应体为空，跳过 json 断言")
        return
    if case.get("check") and case.get("expected"):
        actual = jsonpath.jsonpath(res.json(), case["check"])
        actual = actual[0] if actual else None
        log.info(f"[{case.get('id')}] 断言。预期：{case.get('expected')}, 实际：{actual}")
        assert actual == case.get("expected"), \
            f"断言失败: {case.get('check')} 预期 {case.get('expected')} 实际 {actual}"
    else:
        expected = case.get("expected") or case.get("check")
        log.info(f"文本断言。预期：{expected}, 实际：{res.text[:200]}")
        assert expected in res.text, f"响应文本中未找到 {expected}"


@allure.step("3.数据库断言")
def sql_assert(case, res):
    sql = case.get("sql_check")
    if not sql:
        return
    actual = send_jdbc_query(sql)
    actual = actual[0] if actual else None
    expected = case.get("sql_expected")
    log.info(f"数据库断言。SQL：{sql} | 预期：{expected} | 实际：{actual}")
    assert actual is not None, f"数据库查不到数据：{sql}"
    if expected not in (None, ""):
        assert str(actual) == str(expected), \
            f"数据库值不符：预期 {expected}，实际 {actual}"
