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
    for row in worksheet.iter_rows(min_row=3, values_only=True):
        dict_data = dict(zip(keys, row))
        if dict_data["is_true"] == True:
            dict_list.append(dict_data)
    # 4.关闭文件
    workbook.close()
    return dict_list

