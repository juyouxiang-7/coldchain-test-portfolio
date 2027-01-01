# 冷链跨境物流系统 · 测试工程作品集

面向东南亚水果进口冷链（泰国/越南 → 云南口岸 → 昆明销地仓）的业务系统，以及围绕它建起来的一整套测试工程。
从被测系统到接口/UI 自动化、缺陷台账、CI 流水线，一条链走完。

## 目录

| 目录 | 内容 |
|---|---|
| `01-api-automation` | pytest 数据驱动接口测试，204 条用例（权限与会话 / 行为确认 / P0 场景 / 全量 API / 关系矩阵 / 温控回归六批），带 DB 断言探针 |
| `02-ui-automation` | Playwright + pytest + 页面对象模式的 UI 自动化（162 条 / 52 文件），后台 12 页 + H5 客户/司机/供应商/通关/仓库，含角色权限矩阵；2026-12-26 替换原 Selenium 118 条工程 |
| `03-source-code` | Spring Boot 2.7.18 + MyBatis + MySQL 8 被测系统，含 `ci/` 流水线与 `db/` 建库资产 |
| `04-test-docs` | 测试计划 / 测试点评审 / 用例设计 / 执行记录 / BUG 闭环台账 / 测试报告 / MeterSphere 测试管理平台 / 专项脚本 |
| `05-quality-gate` | 依赖漏洞（OSV）+ 硬编码凭证扫描，基线棘轮式增量卡口，已接入 CI |
| `06-performance` | 性能压测记录：JMeter 计划、复测脚本、造数 SQL、测试报告与汇总证据；原始监控日志已移除 |

> 想快速判断这套资产的水平，按这个顺序看：
> [测试计划](04-test-docs/01-测试计划/) → [用例设计](04-test-docs/03-测试用例/) → [缺陷台账](04-test-docs/05-BUG闭环/缺陷台账.md) → [测试报告](04-test-docs/06-测试报告/) → [CI 流水线](03-source-code/ci/pipeline.sh)

## 一条命令跑完检查

```bash
cd 03-source-code
bash ci/pipeline.sh              # 全流程（默认 --fresh 从零建库 + UI 冒烟）
bash ci/pipeline.sh --skip-ui    # 跳过 UI
bash ci/pipeline.sh --clone      # 例外：克隆开发库基线（仅排查用，会带上开发库手工改动）
```

七个阶段失败即断：环境自检 → 构建+单测+覆盖率 → 重建隔离库 → 打包 → 起服务 → 接口 204 条 → UI 冒烟。

**铁律**：CI 用端口 8085 / 库 `transport_ci`，与开发实例（8084 / `transport_db`）物理隔离；
默认就是 `--fresh`：只读仓库内的建表/迁移/种子资产，不依赖任何本地开发库——这是能在云端跑的前提。

## 基线数字

| 项 | 结果 |
|---|---|
| 单元测试 | 95 个用例，94 通过 / 1 跳过 / 0 失败（2026-12-20；含分页深度上限白盒 4 例） |
| 接口自动化 | 204 条，204 通过 |
| UI 冒烟 | 2 条通过 |
| 性能专项 | 单机业务口径通过：50 线程 163.5 TPS、p95 ≤11ms；长稳 60 分钟 0 错；仅作相对比较，不外推生产容量（见 [06-performance](06-performance/)） |
| 覆盖率 | 指令 12.2% / 分支 6.3% / 行 16.1%（2026-12-20；单测覆盖纯逻辑层，Controller/Mapper 由接口与 UI 覆盖） |

> 数字口径：157 为 11-30 结项口径快照（5 批；口径对照见 [04-test-docs/README.md](04-test-docs/README.md#数字口径)），接口层结项后扩到 204 条 / 6 批，本表取现状。

> **UI 自动化（2026-12-26 切换）**：原 Selenium 118 条 / 21 套件已撤下，仓库 `02-ui-automation/` 现为 **Playwright 162 条 / 52 文件**，全量 `162 passed / 0 failed`（约 3.5 分钟）。
> **CI 分层跑**：push 的 `pipeline` job 走 `--skip-ui`（构建 + 单测 + 接口 204 条）；UI 全量走 `ui-nightly`（每天 02:17 北京时间 / UTC 18:17 定时，避开整点拥塞；或手动 `workflow_dispatch` 填 `ui_case` 以 `pytest -k` 定点复跑）；本地 `pipeline.sh` 不带参数默认跑 `-m smoke`（登录 + 主链）。
> 用例清单、实测对比与框架评估见 [playwright-ui-test-list.md](02-ui-automation/docs/playwright-ui-test-list.md) / [selenium-vs-playwright-comparison.md](02-ui-automation/docs/selenium-vs-playwright-comparison.md)（切换前历史快照） / [playwright-framework-hardening-2026-12-26.md](02-ui-automation/docs/playwright-framework-hardening-2026-12-26.md)。

## 质量门禁

自动化测试管不到"依赖里有没有已知漏洞"和"仓库里有没有明文口令"，这两块单独一道关。

```bash
bash 05-quality-gate/run-scan.sh              # 依赖漏洞 + 工作区凭证
bash 05-quality-gate/run-scan.sh --history    # 加上 git 全历史（发版前/公开前必跑）
```

| 项 | 结果 |
|---|---|
| 依赖漏洞 | 56 个依赖（Maven 45 / PyPI 11）/ 46 条漏洞命中（CRITICAL 4 / HIGH 15 / MEDIUM 18 / LOW 9；最近完整扫描 2026-12-24，需联网）；全部在基线（46 条），卡口只拦基线外新增 |
| 硬编码凭证（工作区） | 0 处 |
| 硬编码凭证（历史） | 0 处（2026-12-20 `--history` 实测；12-01 重写历史清除 24 处旧账） |

门禁走**基线棘轮**：存量漏洞记在 `05-quality-gate/rules/dep-baseline.json`，只拦基线之外的新增。
一次性清零不现实，一上来就全红等于没人会看。详见 [05-quality-gate/README.md](05-quality-gate/README.md)。

## 测试管理平台

654 条用例另做了一份 MeterSphere v2.10.26-lts 导入：Windows + Docker Desktop / WSL2 起 10 个容器，官方 11 列模板转换后一次导入，落库核对 **654 条 / 15 个一级模块 / 77 个模块路径**，`用例编号` 落进「标签」可反查；另在平台侧补录 1 条 BUG-54 对症回归用例（TC-SEC-001），平台内共 655 条（不改用例库 xlsx 与 654 口径）。

平台里还建了 1 个回归测试计划「结项遗留项回归（BUG-54 缓存头）」，关联 3 条用例（含补录的响应头断言）、执行通过（100%）；缺陷 **BUG-54（P3，已关闭）** 挂到这 3 条用例上，走完「计划 → 用例 → 执行 → 缺陷」一圈。

![用例库总览](04-test-docs/09-测试管理平台/01-用例库总览.png)

字段映射、部署踩坑（挂载路径、`my.cnf` 权限导致 Flyway 失败、重复导入 1308 条）与限制见 [09-测试管理平台](04-test-docs/09-测试管理平台/README.md)。

## 工程取舍与保留问题

**库口令一律不入库**。`03-source-code/config/` 与测试脚本的库口令全部走环境变量：
Spring 侧 `${DB_PASSWORD:}`，Python 侧 `os.getenv("DB_PASSWORD")`，仓库里搜不到任何 MySQL 口令。

（代码里能看到的测试账号默认口令写在种子数据和测试配置里，仅用于本地与 CI 演示环境；测试脚本支持用环境变量覆盖，真实环境不得沿用。）

**隔离库而不是共享开发库**。每次建 `transport_ci` 默认（本地与 CI 同一口径）都用 `db/01-建表`（27 表纯结构基线）
+ `db/02-迁移`（V21+ 增量，当前为空）+ `db/03-基线数据` 从零重建；只有显式 `--clone` 才从开发库 `mysqldump`
现场克隆（开发库只读，会打印告警，仅排查用）；
建完由结构探针逐项断言（表数 27、关键列、5 个唯一索引、SEA-001 归属、仓库 6 / 路线 4、名称无重复），
并用 `db/schema.snapshot.json` 做全量结构指纹比对（279 列 / 87 索引，多一列少一个索引都红），
再用 `db/seed.snapshot.json` 比对全表行数（27 张表，种子少一行或多一行都红），
种子严格 INSERT、迁移失败即红，不再有 `INSERT IGNORE` / 失败容忍。

**已知失败要登记，不能靠放宽断言**。`ci/known-issues.txt` 里每条失败用例都写明根因与修法；
白名单外出现新失败直接红灯中断——这样流水线才分得清「老毛病」和「新回归」。

**缺陷台账 172 条**：编号 1~174，其中 87 跳号、122 撤销，有效 172 条，全部关闭（含结项后收口的 BUG-54、性能期 BUG-161/162、Playwright UI 补齐期 2026-12-25 登记、12-26 修复并回归的 BUG-163~173，以及补齐用例时新发现同日修复的 BUG-174；后两批不进 76 条结项口径）。
详见 [`04-test-docs/05-BUG闭环/缺陷台账.md`](04-test-docs/05-BUG闭环/缺陷台账.md)。

### 保留问题

- **覆盖率没有硬门槛**：单测覆盖率当前为指令 12.2% / 分支 6.3% / 行 16.1%，只产出 JaCoCo 报告，未设通过阈值；后续若加，也只按新增或修改代码计算，不对全仓一刀切。
- **质量门禁范围有限**：只查依赖漏洞和硬编码凭证，不覆盖 SQL 注入等代码级漏洞、前端页面和第三方 JS 供应链。
- **性能测试只作同机相对比较**：用于找瓶颈和验证优化，不代表生产环境容量。
- **旧框架风险保留**：Spring Boot 2.7 已停止维护，相关漏洞只能逐条做可达性判断并登记基线；彻底解决需要升级到 Java 17 与 Spring Boot 3.x，不在测试侧单方面改动。
- **测试范围有边界**：多语言、多币种、多浏览器矩阵和真实 IoT 设备未做深测。

## 技术栈

被测系统：Spring Boot 2.7.18 / MyBatis / MySQL 8 / 原生 HTML + JS（23 个页面用 Vue 3 CDN）
测试：pytest + playwright + pymysql / Selenium 4 + POM（2026-12-26 已撤下，历史归档） / JaCoCo / Maven 3.9 / GitHub Actions
测试管理：MeterSphere v2.10.26-lts（Docker Compose 本地部署 10 容器，654 条用例导入）
