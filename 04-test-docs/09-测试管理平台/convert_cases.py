# -*- coding: utf-8 -*-
"""把 654 条用例库总表转成 MeterSphere v2.10 功能用例导入模板格式。

源：04-test-docs/03-测试用例/用例库_654条.xlsx 的「总表」
目标列（官方模板 11 列）：
  用例名称 / 所属模块 / 标签 / 前置条件 / 步骤描述 / 预期结果 / 编辑模式 / 备注 / 用例状态 / 责任人 / 用例等级
映射：
  用例标题 -> 用例名称
  所属主线 + 所属模块 -> 所属模块（/主线/模块）
  用例编号 -> 标签（模板没有编号列，放标签保留可追溯性）
  前置条件 / 操作步骤 / 预期结果 -> 同名
  编辑模式 -> TEXT（文本模式，整段步骤不分行）
  用例等级 -> 优先级
  执行结果/实际结果/关联缺陷 -> 按约定丢弃
"""
import os
import sys
from collections import Counter

import openpyxl

SRC = r"D:/pc/Documents/WorkBuddy-apply/coldchain-portfolio/04-test-docs/03-测试用例/用例库_654条.xlsx"
DST = r"D:/metersphere/tmp/用例库_654条_metersphere.xlsx"

HEADER = ["用例名称", "所属模块", "标签", "前置条件", "步骤描述", "预期结果",
          "编辑模式", "备注", "用例状态", "责任人", "用例等级"]


def s(v):
    if v is None:
        return ""
    return str(v).strip()


def main():
    wb = openpyxl.load_workbook(SRC, data_only=True)
    ws = wb["总表"]
    rows = list(ws.iter_rows(values_only=True))
    hdr = [s(c) for c in rows[0]]
    data = [dict(zip(hdr, r)) for r in rows[1:] if any(c not in (None, "") for c in r)]
    print("source rows:", len(data))

    out_wb = openpyxl.Workbook()
    out = out_wb.active
    out.title = "模版"
    out.append(HEADER)

    lv, mods = Counter(), set()
    for d in data:
        line = s(d.get("所属主线"))
        mod = s(d.get("所属模块"))
        path = "/" + "/".join(x for x in (line, mod) if x)
        out.append([
            s(d.get("用例标题")),
            path,
            s(d.get("用例编号")),
            s(d.get("前置条件")),
            s(d.get("操作步骤")),
            s(d.get("预期结果")),
            "TEXT",
            "",
            "未评审",
            "admin",
            s(d.get("优先级")),
        ])
        lv[s(d.get("优先级"))] += 1
        mods.add(path)

    os.makedirs(os.path.dirname(DST), exist_ok=True)
    out_wb.save(DST)
    print("output:", DST, "rows(excl header):", out.max_row - 1)
    print("levels:", dict(lv))
    print("module paths:", len(mods))
    names = [s(d.get("用例标题")) for d in data]
    print("dup names:", [k for k, c in Counter(names).items() if c > 1][:5])


if __name__ == "__main__":
    main()
