# UI 自动化测试总结（2026-11-22）

> 范围：`D:\py_all_project\coldchain`（Selenium + Pytest + Page Object），覆盖被测系统 `transport_db` 后台 12 页 + C 端 H5 9 页
> 里程碑：评审定稿 → P1~P4 分批落地 → 5 项 RQ 关闭 → **全量合并门禁通过（118 条）**
> 配套文档：用例设计评审与 RQ 台账见 `docs/ui-test-case-review.md`；执行细节见被测项目 `docs/execution-log-UI-full-2026-11-22.md`

## 一、规模

21 个套件文件、pytest 收集 **118 条**（台账 121 条为评审条目口径，合并在同一函数的条目不计重复）。

| 批次 | 套件 | 条数 |
|---|---|---|
| 基线 | test_01~08（登录/任务/采购/业务链/温控/通关/溯源/绑定） | 48 |
| P1（H5 真实用户端） | test_09 登录、test_10 下单链路、test_11 司机台、test_12 溯源、test_13 供应商 | 28 |
| P2（后台表单与权限） | test_14 校验、test_15 权限矩阵 | 20 |
| P3（回收站/通知/筛选） | test_16 报关筛选、test_17 回收站+通知 | 6 |
| P4（报表与勾稽） | test_18 审计、test_19 异常、test_20 统计 | 9 |
| RQ 回归 | test_21 采购分页（I1~I4） | 4 |

## 二、结果

| 轮次 | 结果 |
|---|---|
| 首轮全量（24m40s） | 117 passed / 1 failed |
| 失败修复后复验（12m41s） | 37 passed（test_04+06 共 13；test_14/15/16 共 24） |
| **合并结论** | **118 条全部通过**；失败 1 条定性为脚本缺陷，已修 |

失败用例 `test_04::test_full_chain_with_customs`：断言读到上一步「添加成功」的残留 toast，而 DB 显示 `customs_status` 已由 0→1。修复 = `bk_customs_page.get_toast()` 改观察窗口 + 编辑前等旧提示消失。**非产品缺陷。**

后续同类收口（同日 11:48）：抽出 `BasePage.read_toast()` 公共方法，`bk_task_page` 迁移过去（它是静态扫描下唯一「首命中 + 多段连续读」的页面），调用方 test_02/04/05 复验 **16/16 通过**（11m37s）。

## 三、本轮产出

### 产品缺陷（3 个，均已修复并回归）

| 编号 | 问题 | 修复 |
|---|---|---|
| BUG-121 | H5 司机端无湿度上报入口 | 表单加湿度字段 + 接口透传 `currentHumidity` |
| BUG-123 | 回收站/导入页整页失效 | 补 `<div id="app">`、修 css 路径 404 |
| BUG-124 | 供应商删除被拒却提示"删除成功" | `confirmDelete` 校验 `body.code` 并透传原因 |

### 需求缺口（5 项，已裁决/落地）

| 编号 | 事项 | 处置 |
|---|---|---|
| RQ-04 | 列表无分页 | B 窗口化（purchase/customs 最新 200 条 + 排序修正）+ A 真分页（`/purchase/page` 同 SQL 先筛后分页） |
| RQ-05 | 回收站无彻底删除 | 不做 purge，页面明示「物理清理走运维脚本（JSON 备份可回滚）」 |
| RQ-06① | 审计无时间维度 | `/audit/list` 加 startTime/endTime（半开区间含头含尾）+ 默认近 7 天 |
| RQ-06② | 温度统计无时间口径 | record_time 四档（全部/今日/近7/近30），统计卡/矩阵/异常分析同口径 |

## 四、方法与纪律（沉淀）

1. **预期结果四层来源**：DB 勾稽 > API 互证 > 需求规格 > 页面可观察约定；禁止"拿实现验证实现"。
2. **跳转型操作不做 toast 断言**：单号类一律回库 `_latest_order` 反查（toast 被跳转打断，读不到）。
3. **数据自清**：造数统一 `UI-SEED` 标签 + autouse 自清 fixture；共享单号用例（test_06）加 `decl_no` 精确定位，避免撞行。
4. **防抖基建**：下拉 `_select_dropdown_js`、toast 观察窗口、原生 `confirm` 预覆写、CSSOM 空格归一（`translate(@style,' ','')`）。
5. **环境守卫**：起跑前 `mysql_env.py status`（3306 必须是 MySQL8 真库）+ 重启应用清锁定计数；chromedriver 用本地缓存，避免 Selenium Manager 联网白等 300s。

## 五、遗留与技术债

| 项 | 说明 | 建议 |
|---|---|---|
| TD-02 toast 抢读（主暴露点已收口） | `BasePage.read_toast()` 提供统一观察窗口；`bk_task_page` 已迁移（调用方 test_02/04/05 回归 16/16）。剩余 6 个 page 仍首命中（role/route/supplier/trace/user + H5 四页），静态扫描无「连续两次读 toast」场景 → 潜在低风险 | 新页面一律用 `read_toast`；老页面改到才迁移，不单独重构 |
| 移动端兼容 | 仅覆盖 430×930 一档，未做真机/多分辨率 | 单独立项 |
| 未覆盖页面 | goods/warehouse/node/import（功能薄）、m/customs（页面薄，后端已覆盖） | 有业务关注点时再补 |
| 逻辑关联校验 | 报关单→订单、轨迹→任务 无 DB 外键，属 TD-01 | 业务层校验补齐 |

## 六、复现方式

```bash
# 0. 守卫（必须 OK）
python scripts/mysql_env.py status
# 1. 起应用（旧进程先停，清锁定计数）
java -jar target/coldchain-0.0.1-SNAPSHOT.jar --server.port=8084
# 2. 冒烟 13 检查点
python scripts/smoke_test.py
# 3. 全量 UI（约 25 分钟）
cd D:\py_all_project\coldchain
.venv\Scripts\python.exe -m pytest script -q --tb=short
# 4. 清残留 + 巡检
python scripts/cleanup_test_data.py
python scripts/data_hygiene_check.py
```
