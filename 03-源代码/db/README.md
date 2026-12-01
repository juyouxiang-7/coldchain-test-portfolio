# db · 数据库脚本

三部分：**建表** → **迁移** → **种子基线**。没有 Flyway，手工按序执行，序号就是顺序。

```
db/
├─ 01-建表/transport_db.sql        19 张基础表的 DDL
├─ 02-迁移/V2 ~ V19                17 个增量变更（加表 / 加列 / 加索引 / 加约束）
└─ 03-基线数据/seed_baseline.sql   23 张表的测试数据（只有 INSERT，无 DDL）
```

三者职责不同，不能合并：

- **结构是版本化的**。基础表进 `01-建表`，之后的每次改动追加一个 `V*` 文件，能看出“V15 加了软删列”“V17 修了温度重复插入”，排查历史问题时靠的就是这个。
- **数据是一次性的**。`03-基线数据` 反复执行会主键冲突，所以它不进迁移序列，也不占 V 号。
- **顺序不能换**。没有结构就灌数据，会直接报 1146 表不存在。

## 执行顺序

```bash
mysql -uroot -p < db/01-建表/transport_db.sql
for f in db/02-迁移/V*.sql; do
  echo "== $f"; mysql -uroot -p transport_db < "$f" || break
done
mysql -uroot -p transport_db < db/03-基线数据/seed_baseline.sql
```

迁移全部跑完是 **27 张表** = `01-建表` 19 张 + `02-迁移` 新增 8 张：

| 来源 | 表 |
|---|---|
| `01-建表` | 19 张基础表 |
| V3 | `customer` |
| V9 | `sys_audit_log` |
| V12 | `driver_message` |
| V14 | `transport_notice` |
| V18 | `driver_vehicle_log` |
| V19 | `trace_record`、`transport_route_node`、`failure_analysis` |

## 迁移清单

| 文件 | 作用 |
|---|---|
| `V2__permission_seed.sql` | 权限数据初始化 |
| `V3__customer_cend.sql` | C 端客户表与账号 |
| `V4__payment.sql` | 支付相关字段 |
| `V5__role_accounts.sql` | 司机/供应商 H5 账号字段（`password` / `account_status`） |
| `V6__permission_fix.sql` | 权限数据修正 |
| `V8__exception_workbench.sql` | 异常工作台表 |
| `V9__audit_log.sql` | 审计日志表 |
| `V10__list_indexes.sql` | 列表查询索引（列表慢查的修复） |
| `V11__goods_stock.sql` | 商品库存字段 |
| `V12__message_and_reject.sql` | 消息中心 + 拒单 |
| `V13__supplier_confirm.sql` | 供应商确认 |
| `V14__transport_notice.sql` | 运输通知 |
| `V15__soft_delete.sql` | 全表软删列（回收站基础） |
| `V16__declaration_no_unique.sql` | 报关单号唯一约束 |
| `V17__temperature_idempotent_key.sql` | 温度上报幂等键（防重复采集） |
| `V18__driver_vehicle_log.sql` | 司机车辆变更日志 |
| `V19__missing_tables.sql` | 补建历史遗漏的 3 张表（溯源 / 路线-节点 / AI 失败分析） |

## 两个坑，先说清楚

**① 序列里没有 V7。** 原本 V7 是一份 mysqldump 的种子基线快照，不是结构变更。原项目里同时存在 `V3/V4/V7__seed_baseline.sql` 三份（同一份数据的三个时间点），版本号还和 `V3__customer_cend` / `V4__payment` 撞车——按序号执行必然出错。公开版把三份合并成一份，挪到 `db/03-基线数据/`，所以迁移序列在 V6 之后直接跳到 V8。**这不是漏文件，是有意的。**

**② 种子基线是数据，不是结构。** 它只含 `INSERT`，前提是结构已经建好。它也不该被反复执行覆盖——基线只读不改，测试造数走框架自建自清理（`MNTEST`/`RUN_ID` 前缀）。

**③ V19 是补建遗漏，不是新功能。** 库里一直有 `trace_record` / `transport_route_node` / `failure_analysis` 三张表，但 V2~V18 里没有它们的建表语句（应该是某次手工建表后没补迁移）。后果是：按脚本建库只能得到 24 张表，接着跑 seed 会在导入这三张表的数据时报 **1146 Table doesn't exist**。V19 从生产库 `SHOW CREATE TABLE` 导出补齐，全部 `IF NOT EXISTS`，对已有库重复执行无副作用。

## 基线里有什么

27 张表的干净起点：角色权限矩阵、7 类主数据（供应商/货物/仓库/车辆/司机/路线/节点）、四类单据的样例、审计与回收站的初始态。所有姓名电话都是伪造的（`138000xxxxx`）。

导入后先验一遍（下列脚本属于**测试资产仓库**的 `04-公开版/_自动化/`，不在本仓库内；仅为对照留存，本仓库可跳过此步）：

```bash
cd ..\..\04-公开版
python _自动化/env/mysql_env.py status            # 0 = 真库
python _自动化/05-回归复验/data_hygiene_check.py   # 12 项全 OK
```
