# -*- coding: utf-8 -*-
"""断言：HTTP jsonpath 断言 + 数据库断言（沿用 jkzdh 口径）。

2026-12-13 批F 扩展：新增 4 种「结构断言」。
原框架只会「取一个值，跟一个常量比」，遇到结构类需求就哑了：
    · 返回结构字段齐不齐（要同时验 4 个键）
    · 数组长度对不对
    · 多处数值要不要勾稽（A+B+C 是否等于 D）
    · 接口数组和 DB 多行是否逐项对齐

语法（写在 check 列，必须用英文冒号）：

    keys:$.data            对象键集合是否完整      expected = "userCount,goodsCount"
    len:$.data.dates       数组长度               expected = 30
    sum:$.a,$.b,$.c        多值求和勾稽           expected = 100 或 @$.total
    sum:$.data.values[*]   数组元素求和           同上（[*] 结尾 = 全部元素累加）
    list:$.data.values     数组 ↔ DB 多行逐项比   配 sql_check 多行 + sql_expected = @all

旧写法 $.xxx 行为完全不变，老用例零影响。
"""
import allure
import jsonpath
from send_request import send_jdbc_query, send_jdbc_query_all
from utils.log_util import get_logger

log = get_logger("asserts")

# 结构断言前缀（英文冒号）。中文冒号「keys：」会被 precheck 拦下，不会静默退化。
STRUCT_PREFIX = ("keys", "len", "sum", "list")


def _jsonpath_all(res, path):
    """取 jsonpath 命中的全部值；空结果返回 []（不给 None，省得调用方各自判空）。"""
    return jsonpath.jsonpath(res.json(), path) or []


def _numeric(cid, path, value):
    assert isinstance(value, (int, float)) and not isinstance(value, bool), \
        f"[{cid}] {path} 取到的不是数值：{value!r}（{type(value).__name__}）"
    return value


def _sum_values(cid, res, arg):
    """把 sum: 后面的表达式算成一组参与相加的值（[*] 结尾 = 数组元素全部展开）。"""
    parts = [p.strip() for p in arg.split(",") if p.strip()]
    assert parts, f"[{cid}] sum 断言没写字段：{arg!r}"
    vals = []
    for p in parts:
        node = _jsonpath_all(res, p)
        assert node, f"[{cid}] sum 取不到值：{p}"
        if p.endswith("[*]"):
            vals.extend(_numeric(cid, p, v) for v in node)
        else:
            vals.append(_numeric(cid, p, node[0]))
    return vals


def _struct_assert(case, res, head, arg):
    """keys / len / sum 三种结构断言。list 要 DB 多行，放在 sql_assert 里做。"""
    cid = case.get("id")
    expected = case.get("expected")

    if head == "keys":
        node = _jsonpath_all(res, arg)
        obj = node[0] if node else None
        assert isinstance(obj, dict), \
            f"[{cid}] keys 断言要求 {arg} 返回对象，实际是 {type(obj).__name__}：{obj!r}"
        need = [k.strip() for k in str(expected).split(",") if k.strip()]
        assert need, f"[{cid}] keys 断言没写要检查的键（expected 为空）"
        missing = [k for k in need if k not in obj]
        assert not missing, \
            f"[{cid}] {arg} 缺字段 {missing}；实际键：{sorted(obj.keys())}"
        log.info(f"[{cid}] keys 断言通过：{arg} 含 {need}")
        return

    if head == "len":
        node = _jsonpath_all(res, arg)
        arr = node[0] if node else None
        assert isinstance(arr, list), \
            f"[{cid}] len 断言要求 {arg} 返回数组，实际是 {type(arr).__name__}：{arr!r}"
        assert len(arr) == int(expected), \
            f"[{cid}] {arg} 长度不符：预期 {expected}，实际 {len(arr)}"
        log.info(f"[{cid}] len 断言通过：{arg} 长度 {len(arr)}")
        return

    # sum：多路径相加；路径以 [*] 结尾时把命中值全部累加（数组求和）
    # expected 写 @db 时表示「拿 sql_check 的单值来比」，本层不断言，交给 sql_assert
    vals = _sum_values(cid, res, arg)
    if str(expected).strip() == "@db":
        log.info(f"[{cid}] sum 合计 {sum(vals)}，期望值来自 DB（@db），交由数据库断言比对")
        return

    if isinstance(expected, str) and expected.strip().startswith("@$"):
        exp_path = expected.strip()[1:]
        node = _jsonpath_all(res, exp_path)
        assert node, f"[{cid}] sum 期望值路径取不到：{exp_path}"
        exp = _numeric(cid, exp_path, node[0])
    else:
        exp = expected

    total = sum(vals)
    # round(…,2) 兜 double 精度（如完成率 33.3），整数场景无影响
    assert round(float(total), 2) == round(float(exp), 2), \
        f"[{cid}] 求和勾稽失败：{'+'.join(str(v) for v in vals)} = {total}，预期 {exp}"
    log.info(f"[{cid}] sum 断言通过：{arg} 合计 {total} == {exp}")


def _list_assert(case, res, path):
    """接口数组 ↔ DB 多行，逐项相等。长度不等时直接提示「SQL 是否漏 order by / 是否少过滤」。"""
    cid = case.get("id")
    sql = case.get("sql_check")
    assert sql, f"[{cid}] list 断言必须配 sql_check（多行查询），否则没人跟接口比"

    node = _jsonpath_all(res, path)
    api_list = node[0] if node else None
    assert isinstance(api_list, list), \
        f"[{cid}] 响应里取不到数组 {path}：{api_list!r}"

    try:
        rows = send_jdbc_query_all(sql)
    except Exception as e:  # noqa: BLE001  与 sql_assert 同一套错误收敛策略
        raise AssertionError(
            f"[{cid}] sql_check 执行失败（list 模式），SQL 原文：{sql}\n"
            f"  原始错误：{type(e).__name__}: {e}\n"
            f"  排查顺序：先核对 SQL 拼写，再确认这条 SQL 带 order by "
            f"且排序键与接口顺序一致（list 模式是逐项比，顺序错=全错）"
        ) from e

    db_vals = [r[0] if isinstance(r, (tuple, list)) else r for r in rows]
    assert len(api_list) == len(db_vals), \
        f"[{cid}] 数组长度与 DB 行数不一致：接口 {len(api_list)} 项，DB {len(db_vals)} 行\n" \
        f"  接口：{api_list}\n  DB  ：{db_vals}\n  SQL ：{sql}"
    api_s = [str(v) for v in api_list]
    db_s = [str(v) for v in db_vals]
    assert api_s == db_s, \
        f"[{cid}] 逐项不一致（{path} vs DB）：\n  接口：{api_s}\n  DB  ：{db_s}\n  SQL ：{sql}"
    log.info(f"[{cid}] list 断言通过：{len(api_s)} 项逐项一致")


@allure.step("3.http请求断言")
def http_assert(case, res):
    if not res.text:
        log.info("响应体为空，跳过 json 断言")
        return
    check = case.get("check")
    expected = case.get("expected")

    if isinstance(check, str) and ":" in check:
        head, _, arg = check.partition(":")
        head = head.strip().lower()
        if head in STRUCT_PREFIX:
            if head == "list":
                return  # 需要 DB 多行，交给 sql_assert 做
            return _struct_assert(case, res, head, arg.strip())

    if check and expected:
        actual = jsonpath.jsonpath(res.json(), check)
        actual = actual[0] if actual else None
        log.info(f"[{case.get('id')}] 断言。预期：{expected}, 实际：{actual}")
        assert actual == expected, \
            f"断言失败: {check} 预期 {expected} 实际 {actual}"
    else:
        expected = expected or check
        log.info(f"文本断言。预期：{expected}, 实际：{res.text[:200]}")
        assert expected in res.text, f"响应文本中未找到 {expected}"


@allure.step("3.数据库断言")
def sql_assert(case, res):
    check = case.get("check")
    cid = case.get("id")
    # list 模式：接口数组 ↔ DB 多行，逐项比（长度必须一致）
    if isinstance(check, str) and check.strip().lower().startswith("list:"):
        return _list_assert(case, res, check.split(":", 1)[1].strip())

    # sum + @db：接口侧数组/多值求和，与 DB 单值勾稽（如「各分类计数之和 = 有分类商品总数」）
    if isinstance(check, str) and check.strip().lower().startswith("sum:") \
            and str(case.get("expected")).strip() == "@db":
        sql = case.get("sql_check")
        assert sql, f"[{cid}] sum 断言写 @db 时必须配 sql_check，否则没有对比基准"
        try:
            row = send_jdbc_query(sql)
        except Exception as e:  # noqa: BLE001  与下方同策略
            raise AssertionError(
                f"[{cid}] sql_check 执行失败（sum@db 模式），SQL 原文：{sql}\n"
                f"  原始错误：{type(e).__name__}: {e}"
            ) from e
        assert row and row[0] is not None, f"[{cid}] 数据库查不到数据：{sql}"
        db_val = row[0]
        vals = _sum_values(cid, res, check.split(":", 1)[1].strip())
        total = sum(vals)
        assert round(float(total), 2) == round(float(db_val), 2), \
            f"[{cid}] 求和与 DB 不一致：接口 {'+'.join(str(v) for v in vals)} = {total}，" \
            f"DB = {db_val}；SQL：{sql}"
        log.info(f"[{cid}] sum@db 一致：接口合计 {total} == DB {db_val}")
        return

    sql = case.get("sql_check")
    if not sql:
        return
    try:
        actual = send_jdbc_query(sql)
    except Exception as e:
        # 2026-12-13 批F 实测：sql_check 手填把 from 打成 form，pymysql 抛的是
        # 深层 ProgrammingError 栈，翻到最底才知道是哪条用例、哪句 SQL 出错，
        # 极易误判成「产品查库有问题」。这里收敛成一条指向明确的断言错误。
        raise AssertionError(
            f"[{case.get('id')}] sql_check 执行失败，SQL 原文：{sql}\n"
            f"  原始错误：{type(e).__name__}: {e}\n"
            f"  排查顺序：先逐词核对 SQL 拼写（from/form、表名、字段名），"
            f"再确认列名在该表真实存在；SQL 本身的写法风险由预检脚本负责"
        ) from e
    actual = actual[0] if actual else None
    expected = case.get("sql_expected")
    log.info(f"数据库断言。SQL：{sql} | 预期：{expected} | 实际：{actual}")
    assert actual is not None, f"数据库查不到数据：{sql}"
    # sql_expected 写成 $.xxx → 拿响应里的值来比（API ↔ DB 交叉比对）。
    # 适用于「API 统计值与 DB 聚合结果必须一致」这类口径题：DB 侧写聚合 SQL，
    # 期望值写 jsonpath，一条用例就能验出统计口径是否漂移。
    if isinstance(expected, str) and expected.strip().startswith("$."):
        api_val = jsonpath.jsonpath(res.json(), expected.strip())
        api_val = api_val[0] if api_val else None
        assert api_val is not None, f"响应里取不到 {expected}"
        assert str(actual) == str(api_val), \
            f"API 与 DB 不一致：{expected} = {api_val}（API），DB = {actual}；SQL：{sql}"
        log.info(f"[{case.get('id')}] API↔DB 一致：{api_val}")
        return
    if expected not in (None, ""):
        assert str(actual) == str(expected), \
            f"数据库值不符：预期 {expected}，实际 {actual}"
