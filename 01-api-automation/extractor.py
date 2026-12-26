import allure
import jsonpath
from send_request import send_jdbc_query
from utils.log_util import get_logger

log = get_logger("extractor")

def get_json(case,g_variable,res):
    if case.get("jsonExdata") :
        with allure.step("4.json提取"):
            for key,value in eval(case["jsonExdata"]).items():
                value = jsonpath.jsonpath(res.json(),value)
                g_variable[key] = value[0] if value else None# json匹配不到时返回None
                log.info(f"json提取。键：{key},值：{g_variable[key]}")


def get_sql(case,g_variable):
    if case.get("sqlExdata"):
        with allure.step("4.sql提取"):
            for key,value in eval(case["sqlExdata"]).items():
                value = send_jdbc_query(value)# sql返回的是元组[0]取第一个值
                g_variable[key] = value[0] if value else None
                log.info(f"sql提取。键：{key},值：{g_variable[key]}")