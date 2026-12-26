# 08 · 脚本

这里放**能反复跑**的一次性工具：环境守卫、准入自检、冒烟、规则探针、缺陷复验、数据巡检。
造数脚本与执行器（`exec_r1~r8`、`temp_simulator`、`gen_*`）已移除，产出固化在 [04-用例执行](../04-用例执行/) 与 [05-BUG闭环](../05-BUG闭环/)，原文在 git 历史。

**长期回归资产不在这里**：接口在 [01-api-automation](../../01-api-automation/)，UI 在 [02-ui-automation](../../02-ui-automation/)。

> 注：本目录 `probe_*` / `verify_*` 脚本已执行的结论，2026-12-26 已按顺序转成 Playwright 自动化用例（`02-ui-automation/docs/playwright-ui-test-list.md` G 组 #117~130、H 组 #131~156、I 组 #157~161、J 组 #162 全 UI 拒单退款 E2E，全量 162 passed）。脚本保留为一次性探针/复验工具，不再作为唯一覆盖入口。

## 环境约定

```bash
pip install pymysql openpyxl requests
export DB_PASSWORD=...        # 数据库口令，必填
export ADMIN_PASSWORD=...     # admin 口令，执行/复验类脚本用
```

连接配置统一走 [`lib/_dbconfig.py`](lib/_dbconfig.py)，仓库不存明文口令。默认 `127.0.0.1:3306/transport_db`，应用 `http://localhost:8084`（脚本内 `BASE` 写死，改端口要改脚本）。

`mysql_env.py start/stop` 另需两个变量：`MYSQL_HOME`（真库安装目录，含 `bin/mysqld.exe` 与 `my.ini`）、`MYSQL_DATADIR`（可选，不配则跳过 datadir 比对）。只跑 `status` 不需要这两个。

**跑之前先守门**（以下命令均从仓库根执行）：

```bash
python 04-test-docs/08-脚本/env/mysql_env.py status
# 0 = 3306 上是真库，继续
# 2 = 3306 空，用 start 拉起
# 3 = 3306 上是别的库，停手；连错站点会全链路 500，结论全部作废
```

`env/mysql_env.py` 的判定方式：`@@version` + `@@datadir` + 关键表三合一。

## 04-用例执行 · 准入与探针

| 脚本 | 用途 |
|---|---|
| `precheck_execution.py` | 准入 25 项：库身份 / 应用可达 / 账号 / 用例库 / 台账 / 版本 / 资产 |
| `smoke_test.py` | 冒烟 13 检查点，部署后 5 秒判「没坏」 |
| `probe_class_rules.py` | 类×规则一致性探针（只读判断，造数即清） |
| `probe_b_class_statemachine.py` | B 类单据状态机：4 张单据 × 非法流转，含「通关未放行不得签收」 |
| `probe_d_class_guard.py` | D 类危险操作：删自己 / 停用唯一管理员 / 越权改角色 |
| `probe_e_class_disposal.py` | E 类处置容器：回收站 / 异常工作台 / 通知中心 |
| `probe_concurrent_unique.py` | 并发唯一性：N 线程同名创建，断言只落 1 条且无 500 |
| `probe_chain_e2e.py` | 全链路 22 断言：下单→确认→出发→温控→通关→完成→签收→溯源 |
| `probe_r3.py` | 19 个物理外键「引用不存在 id」的真实行为 |

## 05-回归复验 · 修完证明它真修了

| 脚本 | 用途 |
|---|---|
| `verify_bug74_84.py` | 11 条白盒缺陷复验（真实接口 + DB 断言） |
| `verify_bug87.py` | 车辆状态联动：出发→在途、到达→空闲、取消→空闲 |
| `verify_bug90_99.py` | 10 条数据关联缺陷复验 |
| `verify_bug121.py` | H5 司机端湿度上报全链 |
| `verify_bug125.py` | 删除被采购明细引用的商品必须被拦截 |
| `verify_rq01_85_89.py` | BUG-85/88/89 + RQ-01 四项改动 |
| `verify_rq04_06_api.py` | 服务端分页 + 审计时间范围契约 |
| `verify_rel058.py` | 任务引用的订单号必须存在 |
| `verify_r9_affected.py` | R9 受影响行：回收站恢复链 / 审计口径 |
| `data_hygiene_check.py` | 数据巡检 12 项：孤儿数据、状态漂移、引用完整性 |
| `cleanup_test_data.py` | 造数清理，默认先备份，`--dry-run` 预览 |
| `cleanup_api_probe.py` | 接口探针残留清理 |
| `snapshot_manual_issue.py` | 手工缺陷现场快照：一条命令抓全复现要素 |
| `backup_testdata_20261128_185605.json` | 一次真实删除前的数据备份（33 行），恢复依据 |

## 三条纪律

1. **造数带前缀，跑完必清。** 统一 `MNTEST` 前缀 + 收尾跑 `cleanup_test_data.py`，否则下一轮撞重复。
2. **红了先证产品。** 查 DB：数据有变化 → 脚本抢读（测试侧问题）；DB 无变化 → 才判产品缺陷。
3. **脚本自己收拾现场。** 每个 verify / probe 自带造数与清理，可重复执行，不留残渣。
