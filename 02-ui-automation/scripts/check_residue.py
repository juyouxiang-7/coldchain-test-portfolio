"""测试数据残留巡检：扫描本工程会造的 PW* 前缀数据，发现残留退出码非 0。

用法：python scripts/check_residue.py
说明：只读查询；使用 left(col, 2) 避免 pymysql 把 % 当参数占位符。
"""
import sys

sys.path.insert(0, ".")
from utils.db import q  # noqa: E402

# (表, 列, 中文说明)
CHECKS = [
    ("purchase_order", "order_no", "采购/客户订单号"),
    ("purchase_order", "remark", "采购订单备注"),
    ("purchase_order_item", "order_no", "订单明细"),
    ("transport_task", "task_no", "运输任务号"),
    ("transport_task", "remark", "运输任务备注"),
    ("goods", "goods_no", "商品编号"),
    ("goods", "goods_name", "商品名称"),
    ("warehouse", "warehouse_name", "仓库名称"),
    ("supplier", "supplier_name", "供应商名称"),
    ("logistics_node", "node_name", "节点名称"),
    ("logistics_node", "node_code", "节点编码"),
    ("transport_route", "route_name", "路线名称"),
    ("vehicle", "plate_no", "车牌号"),
    ("driver", "license_no", "司机驾照号"),
    ("sys_user", "username", "后台账号"),
    ("sys_role", "role_name", "角色名称"),
    ("sys_role", "role_code", "角色编码"),
    ("customs_declaration", "declaration_no", "报关单号"),
    ("customs_declaration", "order_no", "报关单订单号"),
    ("temperature", "task_id", "温控记录任务号"),
    ("driver_message", "title", "司机消息标题"),
    ("transport_notice", "title", "通知标题"),
    ("customer", "username", "C 端客户账号"),
]


def main():
    total = 0
    for table, column, label in CHECKS:
        rows = q(f"select count(*) n from `{table}` where lower(left(`{column}`, 2)) = 'pw'")
        n = rows[0]["n"] if rows else 0
        if n:
            total += n
            print(f"[RESIDUE] {table}.{column} ({label}): {n}")
    if total:
        print(f"RESIDUE TOTAL: {total}")
        return 1
    print(f"RESIDUE TOTAL: 0 ({len(CHECKS)} columns checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
