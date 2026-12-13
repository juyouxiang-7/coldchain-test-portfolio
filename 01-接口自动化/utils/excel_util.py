from openpyxl import load_workbook
from config.config import *


def get_excel():
    # 1.打开文件
    # 暂时使用的是绝对路径
    workbook = load_workbook(WORKBOOK)
    # 2.找到对的表
    worksheet = workbook[WORKSHEET]
    # 3.读数据
    dict_list=[] # 组装数据
    # 分别获取key value 然后zip组装 注意类型转换
    keys = [cell.value for cell in worksheet[2]]
    # 表头 key 同样清洗：手填时多敲一个空格，dict 就取不到值，整批字段变 None
    keys = [k.strip() if isinstance(k, str) else k for k in keys]
    for row in worksheet.iter_rows(min_row=3, values_only=True):
        dict_data = dict(zip(keys, row))
        # 单元格文本统一去前后空格。
        # 2026-12-13 批F 实测：method 填成 ' PUT'，urllib3 直接抛
        # `Method cannot contain non-token characters`，报错点在协议的深层栈里，
        # 看不出是表格空格导致；headers 前导空格、pre_sql 前导空格同理。
        # 读入即清洗，一处覆盖所有列，批A~E 一并受益。
        dict_data = {k: (v.strip() if isinstance(v, str) else v)
                     for k, v in dict_data.items()}
        if dict_data["is_true"] == True:
            dict_list.append(dict_data)
    # 4.关闭文件
    workbook.close()
    return dict_list

