# 08 · 脚本

保留下来的都是**能反复跑**的东西：环境守卫、准入自检、冒烟、规则探针、缺陷复验、数据巡检。

造数脚本与一次性执行器（`exec_r1~r8`、`temp_simulator`、`gen_*` 用例生成器）已随仓库精简移除 —— 它们的产出已经固化在 [04-用例执行](../04-用例执行/) 的执行记录和 [05-BUG闭环](../05-BUG闭环/) 的缺陷台账里，原文件在 git 历史可取。

> 接口与 UI 两套 pytest 工程不在本目录，在 [07-自动化](../07-自动化/)。这里是一次性工具与探针，那边是长期回归资产。

## 环境约定

```bash
pip install pymysql openpyxl requests
export DB_PASSWORD=...        # 数据库口令（必须）
export ADMIN_PASSWORD=...     # admin 账号口令（执行/复验类脚本用）
```

数据库配置统一走 [`lib/_dbconfig.py`](lib/_dbconfig.py)，仓库内不存明文口令。脚本默认连 `127.0.0.1:3306/transport_db`，应用默认 `http://localhost:8084`。`MYSQL_BIN` 可指定 mysql 客户端路径，未设时用 PATH 里的 `mysql`。

**跑之前先守门**：

```bash
python 02-测试工程/08-脚本/env/mysql_env.py status
# 0 = 3306 上是 MySQL8 真库（继续）
# 2 = 没起来（拉起）
# 3 = 3306 上是别的库（停手，一切结论作废）
```

## env · 环境

| 脚本 | 用途 |
|---|---|
| `mysql_env.py` | MySQL 环境守卫：`@@version` + `@@datadir` + 关键表存在性三合一，判定 3306 上到底是哪个实例 |

## 04-用例执行 · 准入与探针

| 脚本 | 用途 |
|---|---|
| `precheck_execution.py` | 准入自检 25 项：库身份 / 应用可达 / 账号 / 用例库 / 台账 / 版本 / 资产 |
| `smoke_test.py` | 冒烟 13 检查点，部署后 5 秒判定"没坏" |
| `probe_class_rules.py` | 类×规则一致性探针（只读判断，造数即清） |
| `probe_b_class_statemachine.py` | B 类单据状态机：非法流转 × 4 单据，含通关未放行不得签收（T7~T9） |
| `probe_d_class_guard.py` | D 类危险操作保护（删自己 / 停用唯一管理员 / 越权改角色） |
| `probe_e_class_disposal.py` | E 类处置容器规则（回收站 / 异常工作台 / 通知中心） |
| `probe_concurrent_unique.py` | 并发唯一性：N 线程同名创建，断言"只落 1 条、无 500" |
| `probe_chain_e2e.py` | 全链路 E2E 22 断言：下单→确认→出发→温控→通关→完成→签收→溯源 |
| `probe_r3.py` | 19 个物理外键"引用不存在 id"的真实行为 |

## 05-回归复验 · 缺陷修完证明它真修了

| 脚本 | 用途 |
|---|---|
| `verify_bug74_84.py` | 11 条白盒缺陷复验（真实接口 + DB 断言） |
| `verify_bug87.py` | 车辆状态联动：出发→在途、到达→空闲、取消→空闲 |
| `verify_bug90_99.py` | 10 条数据关联缺陷复验 |
| `verify_bug121.py` | H5 司机端湿度上报全链 |
| `verify_bug125.py` | 删除被引用的商品必须被拦截 |
| `verify_rq01_85_89.py` | BUG-85/88/89 + RQ-01 四项改动验证 |
| `verify_rq04_06_api.py` | 服务端分页 + 审计时间范围契约 |
| `verify_rel058.py` | 任务引用的订单号必须存在（逻辑关联补业务层校验） |
| `verify_r9_affected.py` | R9 受影响行复验（回收站恢复链 / 审计口径） |
| `data_hygiene_check.py` | 数据卫生巡检 12 项：孤儿数据、状态漂移、引用完整性 |
| `cleanup_test_data.py` | 造数清理（默认先备份，`--dry-run` 预览） |
| `cleanup_api_probe.py` | 接口探针残留清理 |
| `snapshot_manual_issue.py` | 手工缺陷现场快照：一条命令抓全复现要素 |
| `backup_testdata_20261128_185605.json` | 一次真实删除前的数据备份（33 行），留作恢复依据 |

## 三条纪律

1. **造数带前缀，跑完必清。** 统一 `MNTEST` 前缀 + 收尾跑 `cleanup_test_data.py`，否则下一轮撞重复。
2. **红了先证产品。** 查 DB：数据有变化 → 脚本抢读（测试侧问题）；DB 无变化 → 才判产品缺陷。
3. **脚本自己收拾现场。** 每个 verify / probe 自带造数与清理，可重复执行，不留残渣。
