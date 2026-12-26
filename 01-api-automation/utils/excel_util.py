from openpyxl import load_workbook
from config.config import *


def _iter_cases(worksheet, with_source=False):
    """读单个 Sheet，返回 is_true 为真的用例列表（字段已去空格）。

    with_source=True 时给每条补 _sheet / _row：
    全量模式（WORKSHEET=ALL）下两百条混在同一份报告里，失败行必须能定位回
    「哪个 Sheet 的第几行」，否则只知道用例编号、不知道去哪个表改。
    """
    # 表头 key 同样清洗：手填时多敲一个空格，dict 就取不到值，整批字段变 None
    keys = [cell.value for cell in worksheet[2]]
    keys = [k.strip() if isinstance(k, str) else k for k in keys]

    cases = []
    for row_no, row in enumerate(worksheet.iter_rows(min_row=3, values_only=True), start=3):
        dict_data = dict(zip(keys, row))
        # 单元格文本统一去前后空格。
        # 2026-12-13 批F 实测：method 填成 ' PUT'，urllib3 直接抛
        # `Method cannot contain non-token characters`，报错点在协议的深层栈里，
        # 看不出是表格空格导致；headers 前导空格、pre_sql 前导空格同理。
        # 读入即清洗，一处覆盖所有列，批A~E 一并受益。
        dict_data = {k: (v.strip() if isinstance(v, str) else v)
                     for k, v in dict_data.items()}
        if dict_data["is_true"] != True:
            continue
        if with_source:
            dict_data["_sheet"] = worksheet.title
            dict_data["_row"] = row_no
        cases.append(dict_data)
    return cases


# 全量模式的执行顺序（不按 Excel 表页先后，按依赖关系）。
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


def get_excel():
    """WORKSHEET 正常时为单批；为 ALL 时按 SHEET_ORDER 汇总全部批次。

    ALL 模式的意义：197 条散在 6 个 Sheet，原来跑全量要执行 6 次 pytest、
    出 6 份报告，CI 上等于没有全量回归。汇总后一条命令、一份汇总。
    """
    workbook = load_workbook(WORKBOOK)
    try:
        if str(WORKSHEET).strip().upper() == "ALL":
            # 命名表优先，未列进 SHEET_ORDER 的新表追加在末尾（不会漏跑）
            names = [n for n in SHEET_ORDER if n in workbook.sheetnames]
            names += [n for n in workbook.sheetnames if n not in SHEET_ORDER]
            dict_list = []
            for name in names:
                dict_list.extend(_iter_cases(workbook[name], with_source=True))
            return dict_list
        # 2.找到对的表
        return _iter_cases(workbook[WORKSHEET])
    finally:
        # 4.关闭文件
        workbook.close()
