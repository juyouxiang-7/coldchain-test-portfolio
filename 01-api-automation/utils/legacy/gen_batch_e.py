# -*- coding: utf-8 -*-
"""【已停用 · 仅作历史参考，跑不起来】2026-12-29 用例事实源迁到 data/cases/*.yml。

原因：源文件 docs/relation-matrix.csv 不在本仓库（REPO 是旧机器路径），批E 的 102 条
早已转存进 xlsx、现为 data/cases/批E_REL矩阵.yml，人工维护；本脚本的写表逻辑还指向
D:\\py_all_project\\... 的旧 xlsx。

历史说明（原样保留）——从 docs/relation-matrix.csv 机械生成「批E_REL矩阵」sheet 追加到 data/测试数据.xlsx。

设计（2026-11-18）：
- 单步执行组（is_true=True）：引用无效新增 / 删除被拒（基线被引用父，实查锚点）/ 逻辑引用行为确认
- 继承与下一波（is_true=False）：引用有效正向（批D CRUD 覆盖）/ 双向绑定（BUG-62/64 已修+test_08 待建）/
  生命周期联动（批B/C 部分覆盖）/ CASCADE 与联动删除（需自建链）
- 差异标注写入备注列，REL 编号保持与矩阵一一对应
"""
import os
import csv
import pymysql
from openpyxl import load_workbook

REPO = r"D:\doubao_work\ColdFreshCrossBorderLogistics"
CSV = REPO + r"\docs\relation-matrix.csv"
XLSX = r"D:\py_all_project\coldchain_api\data\测试数据.xlsx"
NOID = 99999999  # 通用"不存在"引用锚点
RUN = "{{RUN_ID}}"

HEADERS = ['是否执行','编号','模块','场景','标题','请求方式','路径','请求头','url参数',
           'data参数','json参数','文件参数','校验字段','预期结果','数据库校验字段',
           '数据库预期结果','json提取','sql提取','优先级','角色','备注']
CT = '{"Content-Type":"application/json"}'


def q(cur, sql):
    cur.execute(sql)
    return cur.fetchall()


def main():
    rows = list(csv.reader(open(CSV, encoding="utf-8-sig")))[1:]
    conn = pymysql.connect(host="localhost", user="root", password=os.getenv("DB_PASSWORD", ""),
                           database="transport_db", charset="utf8mb4")
    cur = conn.cursor()

    # ── 实查引用锚点：每个 FK 取一个真实被引用的父 id ──
    anchor = {}
    for child, col, parent in [
        ("goods", "supplier_id", "supplier"),
        ("purchase_order", "supplier_id", "supplier"),
        ("purchase_order", "warehouse_id", "warehouse"),
        ("purchase_order_item", "goods_id", "goods"),
        ("transport_route", "start_warehouse_id", "warehouse"),
        ("transport_route", "end_warehouse_id", "warehouse"),
        ("transport_route_node", "route_id", "transport_route"),
        ("transport_route_node", "node_id", "logistics_node"),
        ("transport_task", "route_id", "transport_route"),
        ("transport_task", "vehicle_id", "vehicle"),
        ("transport_task", "driver_id", "driver"),
        ("transport_task", "customs_driver_id", "driver"),
        ("transport_task", "customs_vehicle_id", "vehicle"),
        ("vehicle", "driver_id", "driver"),
        ("sys_user", "role_id", "sys_role"),
        ("sys_role_permission", "role_id", "sys_role"),
        ("sys_role_permission", "permission_id", "sys_permission"),
        ("sys_user_permission", "user_id", "sys_user"),
    ]:
        rs = q(cur, f"SELECT `{col}` FROM `{child}` WHERE `{col}` IS NOT NULL LIMIT 1")
        anchor[(child, col)] = rs[0][0] if rs else None

    # task.customs_driver_id/customs_vehicle_id 优先取非空引用
    rs = q(cur, "SELECT customs_driver_id FROM transport_task WHERE customs_driver_id IS NOT NULL LIMIT 1")
    anchor[("transport_task", "customs_driver_id")] = rs[0][0] if rs else None
    rs = q(cur, "SELECT customs_vehicle_id FROM transport_task WHERE customs_vehicle_id IS NOT NULL LIMIT 1")
    anchor[("transport_task", "customs_vehicle_id")] = rs[0][0] if rs else None

    task_body = ('{"routeId":1,"vehicleId":1,"driverId":1,"%s":%s,'
                 '"cargoType":"E测货","requireTemp":4,'
                 '"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":0}')

    # 子表.列 → (端点, 请求体模板)
    REF_INVALID = {
        "goods.supplier_id": ("/goods/add",
            '{"goodsNo":"E-G-%s","goodsName":"E测货","goodsCategory":"冷冻","supplierId":%d,"standardTemp":4,"standardHumidity":70,"shelfLife":7,"unit":"吨","price":100,"status":1}' % (RUN, NOID)),
        "purchase_order.supplier_id": ("/purchase/add",
            '{"orderNo":"E-PO-S-%s","supplierId":%d,"warehouseId":1,"totalAmount":1000,"currency":"CNY"}' % (RUN, NOID)),
        "purchase_order.warehouse_id": ("/purchase/add",
            '{"orderNo":"E-PO-W-%s","supplierId":1,"warehouseId":%d,"totalAmount":1000,"currency":"CNY"}' % (RUN, NOID)),
        "purchase_order_item.goods_id": ("/item/add",
            '{"orderNo":"PO-20260515-001","goodsId":%d,"goodsNum":1,"unitPrice":1,"subtotal":1}' % NOID),
        "transport_route.start_warehouse_id": ("/route/add",
            '{"routeName":"E线S-%s","startPoint":"A","endPoint":"B","routeDistance":100,"expectedDuration":60,"routeStatus":1,"startWarehouseId":%d}' % (RUN, NOID)),
        "transport_route.end_warehouse_id": ("/route/add",
            '{"routeName":"E线E-%s","startPoint":"A","endPoint":"B","routeDistance":100,"expectedDuration":60,"routeStatus":1,"endWarehouseId":%d}' % (RUN, NOID)),
        "transport_task.route_id": ("/task/add", task_body % ("routeId", NOID)),
        "transport_task.vehicle_id": ("/task/add", task_body % ("vehicleId", NOID)),
        "transport_task.driver_id": ("/task/add", task_body % ("driverId", NOID)),
        "transport_task.customs_driver_id": ("/task/add", task_body % ("customsDriverId", NOID)),
        "transport_task.customs_vehicle_id": ("/task/add", task_body % ("customsVehicleId", NOID)),
        "vehicle.driver_id": ("/vehicle/add",
            '{"plateNo":"E-VH-%s","vehicleType":"冷藏车","maxLoad":10,"tempMin":-18,"tempMax":8,"driverId":%d}' % (RUN, NOID)),
        "sys_user.role_id": ("/user/add",
            '{"username":"E-U-%s","password":"Abc12345@","realName":"E测用户","roleId":%d,"status":1}' % (RUN, NOID)),
    }

    # 子表.列 → 删除端点（父 id 动态实查）
    DEL_OF = {
        "goods.supplier_id": ("/supplier/delete/{a}", ("goods", "supplier_id")),
        "purchase_order.supplier_id": ("/supplier/delete/{a}", ("purchase_order", "supplier_id")),
        "purchase_order.warehouse_id": ("/warehouse/delete/{a}", ("purchase_order", "warehouse_id")),
        "purchase_order_item.goods_id": ("/goods/delete/{a}", ("purchase_order_item", "goods_id")),
        "transport_route.start_warehouse_id": ("/warehouse/delete/{a}", ("transport_route", "start_warehouse_id")),
        "transport_route.end_warehouse_id": ("/warehouse/delete/{a}", ("transport_route", "end_warehouse_id")),
        "transport_route_node.route_id": ("/route/delete/{a}", ("transport_route_node", "route_id")),
        "transport_route_node.node_id": ("/logisticsNode/delete/{a}", ("transport_route_node", "node_id")),
        "transport_task.route_id": ("/route/delete/{a}", ("transport_task", "route_id")),
        "transport_task.vehicle_id": ("/vehicle/delete/{a}", ("transport_task", "vehicle_id")),
        "transport_task.driver_id": ("/driver/delete/{a}", ("transport_task", "driver_id")),
        "vehicle.driver_id": ("/driver/delete/{a}", ("vehicle", "driver_id")),
        "sys_user.role_id": ("/role/delete/{a}", ("sys_user", "role_id")),
    }

    def rel_key(text):
        # 从测试点文本提取 子表.列 或 逻辑引用两端
        t = text.replace("（", "(").split("(")[0].strip()
        return t

    out = []
    n_exec = n_skip = 0
    for rel_id, cat, point, expect, channel, prio in rows:
        base = [rel_id, "数据关联-" + cat, prio or "P2"]
        if cat == "引用有效性" and "引用不存在的" in point:
            key = rel_key(point).replace(" 新增时引用不存在的 ", "|").split("|")[0]
            if key in REF_INVALID:
                path, body = REF_INVALID[key]
                out.append([True, rel_id, base[1], "引用无效新增", point, "POST", path, CT,
                            None, None, body, None, "$.code", 400, None, None, None, None,
                            prio, "admin",
                            f"批E：引用无效应 400（500=未处理缺口，200=校验缺失缺口）锚点id={NOID} TP:{expect}"])
                n_exec += 1
            else:
                out.append([False, rel_id, base[1], "引用无效新增", point, None, None, None,
                            None, None, None, None, None, None, None, None, None, None,
                            prio, "", "下一波：无 API 写入端点暴露该 FK，接口层不可达（缺口待挂账）"])
                n_skip += 1
        elif cat == "引用有效性":  # 引用合法存在 → 成功
            out.append([False, rel_id, base[1], "引用有效正向", point, None, None, None,
                        None, None, None, None, None, None, None, None, None, None,
                        prio, "", "✅继承：批D 全量API 自建→查 正向 CRUD 链已覆盖"])
            n_skip += 1
        elif cat == "引用完整性":
            if "CASCADE" in point or "sys_role_permission" in point or "sys_user_permission" in point \
               or "transport_task.driver_id" in point and "task" in point:
                pass
            if "CASCADE" in expect or "CASCADE" in point:
                out.append([False, rel_id, base[1], "删除级联", point, None, None, None,
                            None, None, None, None, None, None, None, None, None, None,
                            prio, "", "下一波：CASCADE 需自建父子链验证，禁用基线数据（防级联破坏权限配置）"])
                n_skip += 1
            elif "被 transport_task" in point or "transport_task.driver_id" in point or "task.driver_id" in point:
                out.append([False, rel_id, base[1], "删除被拒", point, None, None, None,
                            None, None, None, None, None, None, None, None, None, None,
                            prio, "", "下一波：BUG-48 设计为删任务先清异常（联动删除），需自建 task+exception 链验证语义，不能用基线"])
                n_skip += 1
            else:
                key = point.replace("删除 ", "").replace(" 记录", "").split("（")[0].strip()
                m = None
                for k, (path_t, ak) in DEL_OF.items():
                    # 匹配"被 xxx.col 引用"
                    if k in point:
                        m = (path_t, ak)
                        break
                if m:
                    path_t, ak = m
                    a = anchor.get(ak)
                    if a is None:
                        out.append([False, rel_id, base[1], "删除被拒", point, None, None, None,
                                    None, None, None, None, None, None, None, None, None, None,
                                    prio, "", f"下一波：基线无 {ak} 引用数据，需自建链"])
                        n_skip += 1
                        continue
                    path = path_t.replace("{a}", str(a))
                    out.append([True, rel_id, base[1], "删除被拒", point, "DELETE", path, None,
                                None, None, None, None, "$.code", 400, None, None, None, None,
                                prio, "admin",
                                f"批E：删被引用父(实查锚点 {ak}={a})应被拒；400=业务友好 / 500=DB拒未处理(挂不友好缺口) / 200=严重缺口"])
                    n_exec += 1
                else:
                    out.append([False, rel_id, base[1], "删除被拒", point, None, None, None,
                                None, None, None, None, None, None, None, None, None, None,
                                prio, "", "下一波：无删除端点映射"])
                    n_skip += 1
        elif cat == "逻辑引用校验":
            if "purchase_order.order_no" in point and "transport_task" in point:
                out.append([True, rel_id, base[1], "逻辑引用", point, "POST", "/task/add", CT,
                            None, None,
                            '{"routeId":1,"vehicleId":1,"driverId":1,"orderNo":"E-NOSUCH-PO-%s","cargoType":"E测货","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":0}' % RUN,
                            None, "$.code", 400, None, None, None, None, prio, "admin",
                            "批E：任务引用不存在订单号应 400（⚠️行为确认：200=校验缺失缺口）"])
                n_exec += 1
            elif "customs_declaration" in point:
                out.append([True, rel_id, base[1], "逻辑引用", point, "POST", "/customs/add", CT,
                            None, None,
                            '{"orderNo":"E-NOSUCH-PO-%s","cargoName":"E测货","origin":"泰国","weight":1,"value":100,"port":"友谊关"}' % RUN,
                            None, "$.code", 400, None, None, None, None, prio, "admin",
                            "批E：报关引用不存在订单号应 400（⚠️行为确认：200=校验缺失缺口）"])
                n_exec += 1
            elif "temperature" in point and "引用不存在" in point:
                out.append([True, rel_id, base[1], "逻辑引用", point, "POST", "/temperature/add", CT,
                            None, None,
                            '{"taskId":"E-NOSUCH-TK-%s","vehiclePlate":"TH-12345","currentTemp":4.0,"minTemp":2,"maxTemp":8,"status":1,"recordTime":"2026-11-18T15:00:00","location":"E测"}' % RUN,
                            None, "$.code", 400, None, None, None, None, prio, "admin",
                            "批E：温度引用不存在任务号应 400（⚠️行为确认；BUG-22 混存口径延伸）"])
                n_exec += 1
            elif "monitor" in point and "引用不存在" in point:
                out.append([True, rel_id, base[1], "逻辑引用", point, "POST", "/monitor/add", CT,
                            None, None,
                            '{"taskId":%d,"vehicleId":%d,"recordTime":"2026-11-18T15:00:00","currentTemp":4.0,"currentHumidity":80,"location":"E测","speed":60,"tempStatus":1,"deviceNo":"E-DEV-01"}' % (NOID, NOID),
                            None, "$.code", 400, None, None, None, None, prio, "admin",
                            "批E：监控引用不存在任务/车辆应 400（⚠️行为确认；monitor.task_id 数值口径 vs temperature 字符串口径）"])
                n_exec += 1
            else:
                out.append([False, rel_id, base[1], "逻辑引用", point, None, None, None,
                            None, None, None, None, None, None, None, None, None, None,
                            prio, "", "下一波：无 API 写入端点（如 trace 无 add，写入仅内部触发）"])
                n_skip += 1
        elif cat == "混存一致性":
            if "driver.vehicle_plate" in point:
                out.append([False, rel_id, base[1], "双向绑定", point, None, None, None,
                            None, None, None, None, None, None, None, None, None, None,
                            prio, "", "✅继承：BUG-62/64 修复回归覆盖（解绑置NULL+重绑双向一致已验证）；test_08_binding UI 套件待建"])
            elif "temperature" in point:
                out.append([False, rel_id, base[1], "混存一致性", point, None, None, None,
                            None, None, None, None, None, None, None, None, None, None,
                            prio, "", "挂账：BUG-22 口径混存（temperature 存 taskNo 字符串）；E 组行为确认定性后统一整改"])
            else:
                out.append([False, rel_id, base[1], "混存一致性", point, None, None, None,
                            None, None, None, None, None, None, None, None, None, None,
                            prio, "", "挂账/下一波：monitor 数值口径 vs temperature 字符串口径，整改随 BUG-22"])
            n_skip += 1
        elif cat == "双向绑定":
            out.append([False, rel_id, base[1], "双向绑定", point, None, None, None,
                        None, None, None, None, None, None, None, None, None, None,
                        prio, "", "✅继承：BUG-62/64 修复回归已覆盖双向同步核心路径；UI 四向操作归 test_08_binding（待建）"])
            n_skip += 1
        elif cat == "生命周期联动":
            out.append([False, rel_id, base[1], "生命周期联动", point, None, None, None,
                        None, None, None, None, None, None, None, None, None, None,
                        prio, "", "批B/批C 链路用例（TC-CHAIN/TC-ESCENE）部分覆盖；剩余待下一波逐条对齐定性"])
            n_skip += 1
        elif cat == "跨接口一致性":
            out.append([False, rel_id, base[1], "跨接口一致", point, None, None, None,
                        None, None, None, None, None, None, None, None, None, None,
                        prio, "", "下一波：列表/详情/统计引用名展示一致性，随 UI 套件与报告定性"])
            n_skip += 1
        elif cat == "孤立表声明":
            out.append([False, rel_id, base[1], "声明", point, None, None, None,
                        None, None, None, None, None, None, None, None, None, None,
                        prio, "", "声明条目：无外键孤立表，关联覆盖按业务字段走，无需接口执行"])
            n_skip += 1
        else:
            out.append([False, rel_id, base[1], cat, point, None, None, None,
                        None, None, None, None, None, None, None, None, None, None,
                        prio, "", "下一波"])
            n_skip += 1

    wb = load_workbook(XLSX)
    if "批E_REL矩阵" in wb.sheetnames:
        del wb["批E_REL矩阵"]
    ws = wb.create_sheet("批E_REL矩阵")
    ws.append(HEADERS)
    for r in out:
        ws.append(r)
    wb.save(XLSX)
    print(f"批E_REL矩阵 生成完成：执行 {n_exec} 条 / 继承挂账 {n_skip} 条 / 共 {len(out)} 条")


if __name__ == "__main__":
    raise SystemExit("已停用：批E 在 data/cases/批E_REL矩阵.yml 人工维护；源 CSV 不在本仓库")
