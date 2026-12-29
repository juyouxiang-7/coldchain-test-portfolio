# db · 数据库脚本

三部分：**结构基线** → **增量迁移** → **种子基线**。没有 Flyway，手工按序执行，文件名编号就是顺序。

```
db/
├─ 01-建表/transport_db.sql        结构基线：27 张表纯 DDL，不含任何 INSERT
├─ 02-迁移/
│  ├─ README.md                   增量规则（下一次结构变更是 V21）
│  └─ 历史/                         V2 ~ V20 已归档（效果已固化进基线，不参与新库构建）
├─ 03-基线数据/
│  ├─ seed_baseline.sql            22 张表的基线数据（只有 INSERT，无 DDL）
│  └─ seed_test_accounts.sql       H5 测试账号（driver1 / supplier1）
├─ schema.snapshot.json            结构指纹快照：27 张表全部列 + 全部索引，供建库阶段比对
└─ seed.snapshot.json              种子行数快照：27 张表各自 count(*)，供建库阶段比对
```

## 职责与规则

- **基线只读不改**。`01-建表` 是 2026-12-29 用「旧 01 + V2~V20 迁移」从零建出的最终结构，已用 `mysqldump --no-data` 固化成 27 张表。后续任何结构变更（加表 / 加列 / 加索引 / 加约束）一律新增 `db/02-迁移/V21__说明.sql`，按编号执行。
- **数据只走种子**。业务数据全部在 `03-基线数据/`，严格 `INSERT`；有重复行或违反唯一约束会**直接建库失败**，不再用 `INSERT IGNORE` 或先清表来掩盖。
- **顺序不能换**。建表 → 迁移 → 种子；没有结构就灌数据直接报 `1146 表不存在`。
- **库不是手工雕出来的**：禁止只对开发库执行 DDL/DML 而不同步脚本；改完脚本用 `--fresh` 从零重建才算数。

## 从零建库（CI `--fresh` 走的就是这条）

```bash
# 0) 空库
mysql -uroot -p -e "DROP DATABASE IF EXISTS transport_ci; CREATE DATABASE transport_ci CHARACTER SET utf8mb4;"
# 1) 结构基线
mysql -uroot -p transport_ci < db/01-建表/transport_db.sql
# 2) 增量迁移（当前为 0 个；以后有 V21+ 才需要跑）
for f in $(ls db/02-迁移/*.sql 2>/dev/null | sort -V); do mysql -uroot -p transport_ci < "$f" || exit 1; done
# 3) 种子数据 + H5 测试账号
mysql -uroot -p transport_ci < db/03-基线数据/seed_baseline.sql
mysql -uroot -p transport_ci < db/03-基线数据/seed_test_accounts.sql
```

## 建库门禁（`ci/pipeline.sh` 结构探针）

`--fresh` 建完后逐项断言，任一不过直接失败，不让坏库进入用例执行：

| 断言 | 期望 |
|---|---|
| 表数量 | 27 张 |
| 关键列 | `sys_user(username,password,role_id)`、`sys_role(role_name,role_code)`、`transport_task(task_no,order_no,task_status)`、`purchase_order(order_no,supplier_id)` |
| 唯一索引 | `warehouse.uk_warehouse_name`、`supplier.uk_supplier_name`、`logistics_node.uk_node_code`、`transport_route.uk_route_name`、`temperature.uq_temp_report` |
| 种子关键值 | `goods` 中 `SEA-001` 的 `supplier_id=1`；`warehouse` 6 条、`transport_route` 4 条 |
| 名称唯一性 | 仓库名 / 供应商名 / 节点编码 / 路线名均无重复分组 |
| **结构指纹** | `db/schema.snapshot.json` 与实际库逐项一致：27 张表的全部列（279 条）+ 全部索引（87 条）；任一条增删改即失败 |
| **种子行数指纹** | `db/seed.snapshot.json` 与 `--fresh` 建成的库逐表一致：27 张表各自 `count(*)`；多一行、少一行、多张表都失败（仅 fresh 路径校验） |

**结构指纹怎么用**：探针只点名了 5 个唯一索引，其他表结构被改坏（少一列、丢一个索引）探针看不出来，要靠指纹兜底。
`ci/schema_fingerprint.py --check db/schema.snapshot.json` 由 `pipeline.sh` 在探针后自动执行；
有意改结构时（写 V21 迁移、或换了基线）执行
`python ci/schema_fingerprint.py --update db/schema.snapshot.json` 重写快照，**与迁移一并提交到同一 commit**
——快照的 diff 就是这次结构变更的清单。连接参数走环境变量 `DB_HOST/DB_PORT/DB_USER/DB_NAME/DB_PASSWORD`。

**种子行数指纹怎么用**：探针只断言了 `SEA-001` 归属、仓库 6 条、路线 4 条这几项，种子里被误删一行、多插一行、整张表被清掉，建库阶段看不出来，要等某条用例跑到才挂。
`ci/seed_snapshot.py --check db/seed.snapshot.json` 由 `pipeline.sh` 在结构指纹之后自动执行，逐表 `count(*)` 与快照比对，差异打印「哪张表快照几行、实际几行」并以退出码 1 中断；
有意改种子（增删 seed 行、改测试账号）时执行
`python ci/seed_snapshot.py --update db/seed.snapshot.json` 重写快照，**与 seed 一并提交**。
只记行数、不做逐行 checksum（跨 MySQL 小版本 / 排序规则易误报）；仅 `--fresh` 路径校验，`--clone` 的开发库本来就会漂。

## 历史：为什么 V2~V20 归档了

2026-12-28 夜间 UI 回归（`--fresh` 从零建库）挂 2 条，暴露旧结构的两处历史债：

1. 旧 `01-建表` 已含部分最终列（如 `supplier_confirm_time`），再跑早期 `ALTER ADD COLUMN` 必然报 `Duplicate column`（V13），旧流水线只能写 `warn 迁移失败（预期内）` 放行——失败不算失败，是坏味道。
2. 旧 `01-建表` 自带 30 条老快照 INSERT，和 seed 撞主键，所以旧流水线先 `DELETE` 清表、再把 seed 改成 `INSERT IGNORE`；结果 seed 里 7 组重复温度行被静默吞掉，掩盖了数据问题。

重构（2026-12-29）：基线从零建出的最终结构一次固化 → V2~V20 归档到 `历史/` → seed 去掉 7 组重复温度行（按 V17 规则每组保留 `status=0` 优先、其次最小 id）→ 流水线 `--fresh` 取消失败容忍、取消清表与 `INSERT IGNORE`、探针加唯一索引与种子断言。

归档的 18 个迁移仍在 `02-迁移/历史/` 留档，说明如下（V1 = 基线，序列里没有 V7：原本是种子快照，已并入 `03-基线数据/`）：

| 文件 | 作用 |
|---|---|
| `V2__permission_seed.sql` | 权限数据初始化 |
| `V3__customer_cend.sql` | C 端客户表与账号 |
| `V4__payment.sql` | 支付相关字段 |
| `V5__role_accounts.sql` | 司机/供应商 H5 账号字段（`password` / `account_status`） |
| `V6__permission_fix.sql` | 权限数据修正 |
| `V8__exception_workbench.sql` | 异常工作台表 |
| `V9__audit_log.sql` | 审计日志表 |
| `V10__list_indexes.sql` | 列表查询索引 |
| `V11__goods_stock.sql` | 商品库存字段 |
| `V12__message_and_reject.sql` | 消息中心 + 拒单 |
| `V13__supplier_confirm.sql` | 供应商确认 |
| `V14__transport_notice.sql` | 运输通知 |
| `V15__soft_delete.sql` | 全表软删列（回收站基础） |
| `V16__declaration_no_unique.sql` | 报关单号唯一约束 |
| `V17__temperature_idempotent_key.sql` | 温度上报幂等键（防重复采集） |
| `V18__driver_vehicle_log.sql` | 司机车辆变更日志 |
| `V19__missing_tables.sql` | 补建历史遗漏的 3 张表（溯源 / 路线-节点 / AI 失败分析） |
| `V20__unique_name_indexes.sql` | 4 个名称唯一索引（仓库 / 供应商 / 节点 / 路线） |

历史坑备忘：V19 补建的 3 张表说明此前存在“手工建表后没写迁移”；V7 缺号说明曾有三份撞车的种子快照已合并。归档后这些坑不再影响从零建库。

## 基线里有什么

27 张表的干净起点：角色权限矩阵、7 类主数据（供应商/货物/仓库/车辆/司机/路线/节点）、四类单据的样例、审计与回收站的初始态。所有姓名电话都是伪造的（`138000xxxxx`）。

## 后续改进（未做）

- **迁移工具化**：引入 Flyway 或 Liquibase，用 `schema_version` 表记录已执行版本，替代“按文件名排序手工执行”；基线转为 `V1`，之后的变更走 `V21+`。当前改动量大、收益低，暂不做，列入后续计划。
