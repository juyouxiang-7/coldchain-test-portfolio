# -*- coding: utf-8 -*-
"""用例读取层：读 data/cases/*.yml（一批一个文件，批A~批F）。

2026-12-29 从 data/测试数据.xlsx 迁到 YAML（原因见 utils/xlsx_to_yml.py 头）。
对外接口保持不变：get_excel() 返回 case dict 列表，pytest 参数化、precheck、
run.py 统计都走这里，迁移不用改用例写法。
"""
import os

import yaml

from config.config import *

# 用例字段（与 data/cases/README.md 的字段表一致；顺序即 YAML 里字段顺序）
KEYS = ["is_true", "id", "feature", "story", "title", "method", "path", "headers",
        "params", "data", "json", "files", "check", "expected", "sql_check",
        "sql_expected", "jsonExdata", "sqlExdata", "prio", "role", "note", "pre_sql"]

# 全量模式的执行顺序（不按文件名先后，按依赖关系）。
# 批A 会打 401 触发 reset_sessions、批F 有 pre_sql 造数，顺序颠倒会让「谁污染了谁」
# 这类失败无法复现；固定顺序后才能说「这条红了是产品问题，不是上一条留下的坑」。
SHEET_ORDER = [
    "批A_权限与会话",
    "批B_行为确认",
    "批C_P0场景",
    "批D_全量API",
    "批E_REL矩阵",
    "批F_温控回归",
]


def _read_file(path):
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or []
    if not isinstance(data, list):
        raise ValueError("%s：顶层应为用例列表（每条以 - 开头）" % os.path.basename(path))
    return data


def load_all(cases_dir=None):
    """读 data/cases/ 下全部 yml，返回 {批名: [case dict, ...]}。

    批名 = 文件名去掉 .yml（如「批F_温控回归」）。
    """
    d = cases_dir or CASES_DIR
    out = {}
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if not fn.endswith((".yml", ".yaml")):
            continue
        out[fn.rsplit(".", 1)[0]] = _read_file(os.path.join(d, fn))
    return out


def ordered_names(sheets):
    """执行顺序：SHEET_ORDER 里的批次在前（依赖关系定死），新增批次追加在末尾。"""
    names = [n for n in SHEET_ORDER if n in sheets]
    names += [n for n in sheets if n not in SHEET_ORDER]
    return names


def _iter_cases(name, cases, with_source=False):
    """把 YAML 的用例列表转成执行用的 dict 列表。

    - 缺的 key 补 None（YAML 里空字段不写，省得每个文件塞一堆 null）；
    - 字符串统一去首尾空格（与 Excel 版读取行为一致，防 ' PUT' 这类手填错）：
      2026-12-13 批F 实测 method 填成 ' PUT'，urllib3 直接抛
      `Method cannot contain non-token characters`，报错点在协议的深层栈里，
      看不出是空格导致；headers 前导空格、pre_sql 前导空格同理。
      读入即清洗，一处覆盖所有字段，批A~F 一并受益。
    - 只返回 is_true 为真布尔 True 的行；
    with_source=True 时补 _sheet / _row（_row = 该批 YAML 里第几条，1 起）：
    全量模式两百条混在一份报告里，失败行要能定位回「哪个文件第几条」。
    """
    out = []
    for idx, raw in enumerate(cases, start=1):
        if not isinstance(raw, dict):
            raise ValueError("%s 第 %d 条不是字典（YAML 缩进或 - 位置错了）" % (name, idx))
        case = {k: raw.get(k) for k in KEYS}
        for k, v in raw.items():
            if k not in case:
                case[k] = v
        case = {k: (v.strip() if isinstance(v, str) else v) for k, v in case.items()}
        if case.get("is_true") is not True:
            continue
        if with_source:
            case["_sheet"] = name
            case["_row"] = idx
        out.append(case)
    return out


def get_excel():
    """WORKSHEET 正常时为单批；为 ALL 时按 SHEET_ORDER 汇总全部批次。

    ALL 模式的意义：204 条散在 6 个批次，原来跑全量要执行 6 次 pytest、
    出 6 份报告，CI 上等于没有全量回归。汇总后一条命令、一份汇总。
    """
    sheets = load_all()
    if not sheets:
        raise FileNotFoundError("data/cases/ 下没有 yml 用例文件")
    target = str(WORKSHEET).strip()
    if target.upper() == "ALL":
        dict_list = []
        for name in ordered_names(sheets):
            dict_list.extend(_iter_cases(name, sheets[name], with_source=True))
        return dict_list
    if target not in sheets:
        raise KeyError("没有批次 %r，现有：%s" % (target, ordered_names(sheets)))
    return _iter_cases(target, sheets[target])
