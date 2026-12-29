# -*- coding: utf-8 -*-
"""一次性迁移：data/测试数据.xlsx → data/cases/*.yml（2026-12-29）

背景：xlsx 是二进制，git diff 只显示「Binary files differ」，改一行用例看不出改了
什么、评审看不出来、冲突没法按行合并。用例改用 YAML 作为事实源后：
  - 每条用例一个 dict，一个批次一个文件（批A~批F），git diff 能逐行看；
  - 读取入口仍是 utils/excel_util.py 的 get_excel()，pytest / precheck 不用改写法。

规则：
  - 表头两行：第 1 行中文、第 2 行 key；转出时只保留第 2 行的 key 作 YAML 字段名。
  - 数据从第 3 行起；全空行跳过；空单元格（''）与 None 都不写出（读入时补齐为 null）。
  - 值类型原样保留：is_true 为布尔、expected / sql_expected 保留 int/float。

用法：
    cd 01-api-automation
    /d/python/python.exe utils/xlsx_to_yml.py            # 导出到 data/cases/
    /d/python/python.exe utils/xlsx_to_yml.py --verify   # 导出后逐条与 xlsx 比对
"""
import os
import sys

import openpyxl
import yaml

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(_ROOT, "data", "测试数据.xlsx")
OUT_DIR = os.path.join(_ROOT, "data", "cases")

HEADER = (
    "# {name} —— 用例事实源（YAML，可直接改；改完跑 run.py --check 或 utils/precheck.py）\n"
    "# 字段说明见 data/cases/README.md；`is_true: true` 才会被执行\n"
)


def read_sheets(path):
    """返回 {sheet: [ {key: value}, ... ]}（按 workbook 内顺序）。"""
    wb = openpyxl.load_workbook(path, read_only=True)
    out = {}
    try:
        for ws in wb.worksheets:
            keys = [c.value for c in ws[2]]
            keys = [k.strip() if isinstance(k, str) else k for k in keys]
            cases = []
            for row in ws.iter_rows(min_row=3, values_only=True):
                if not any(v not in (None, "") for v in row):
                    continue
                case = {}
                for k, v in zip(keys, row):
                    if k is None:
                        continue
                    if v == "":
                        v = None
                    if v is not None:
                        case[k] = v
                cases.append(case)
            out[ws.title] = cases
    finally:
        wb.close()
    return out


def dump_sheet(name, cases):
    path = os.path.join(OUT_DIR, name + ".yml")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(HEADER.format(name=name))
        yaml.safe_dump(cases, f, allow_unicode=True, sort_keys=False,
                       default_flow_style=False, width=100000)
    return path


def verify(sheets):
    """读回 yml，与 xlsx 读出的逐条比对（条数、顺序、每字段值）。"""
    bad = 0
    for name, cases in sheets.items():
        path = os.path.join(OUT_DIR, name + ".yml")
        with open(path, encoding="utf-8") as f:
            back = yaml.safe_load(f) or []
        if len(back) != len(cases):
            print("  条数不一致 %s: xlsx=%d yml=%d" % (name, len(cases), len(back)))
            bad += 1
            continue
        for i, (a, b) in enumerate(zip(cases, back), start=1):
            if a != b:
                bad += 1
                if bad <= 5:
                    ka = set(a) | set(b)
                    for k in ka:
                        if a.get(k) != b.get(k):
                            print("  差异 %s #%d %s: xlsx=%r yml=%r"
                                  % (name, i, k, a.get(k), b.get(k)))
    print("往返校验：%s（%d 个文件 / %d 条）"
          % ("一致" if bad == 0 else "%d 处不一致" % bad, len(sheets), sum(len(v) for v in sheets.values())))
    return bad == 0


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    sheets = read_sheets(SRC)
    for name, cases in sheets.items():
        dump_sheet(name, cases)
        print("  %-16s %3d 条（执行 %d）" % (name, len(cases),
                                             sum(1 for c in cases if c.get("is_true") is True)))
    print("已导出到 %s" % OUT_DIR)
    if "--verify" in sys.argv:
        return 0 if verify(sheets) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
