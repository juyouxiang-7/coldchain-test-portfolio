# coldchain UI 自动化（Playwright + pytest）

被测系统：跨境电商冷链运输管理平台（Spring Boot `:8084` / MySQL `transport_db`）。
覆盖后台管理端（admin / viewer1 / dispatcher1）与 H5 移动端（客户 / 司机 / 供应商 / 通关）。
本工程即仓库 `02-ui-automation/`（2026-12-26 由原 Selenium 118 条工程替换为 Playwright 162 条）。
用例清单与实测结果在 `docs/`；CI 由仓库 `.github/workflows/ci.yml` 的 `ui-nightly` 与 `03-source-code/ci/pipeline.sh` 驱动。

## 目录结构

```
02-ui-automation/
├─ config.py                 # 环境变量 / .env 加载、URL、账号、DB 配置
├─ conftest.py               # 夹具（登录态复用、页面工厂）、失败截图/日志、报告钩子
├─ pytest.ini                # 默认参数、标记、超时、重试、报告路径
├─ requirements.txt          # 锁定依赖
├─ .env.example              # 环境变量模板（复制为 .env）
├─ pages/                    # 页面对象（PO）
│  ├─ api.py                 # ApiSession：接口级会话（仅 pages 层可 import requests）
│  ├─ h5.py                  # H5 页面对象
│  └─ backend/               # 后台 19 个页面对象 + BasePage 公共方法
├─ utils/
│  ├─ db.py                  # 仅 queries/seed 调用的底层 SQL 执行器
│  ├─ queries.py             # 只读查询函数（tests 不写 SQL）
│  └─ seed.py                # 造数 / 清理 / 状态重置函数（PW 前缀）
├─ tests/                    # 用例（52 文件 / 162 条）
├─ scripts/
│  ├─ preflight.py           # 运行前自检：服务、数据库、管理员登录
│  ├─ check_residue.py       # PW 测试数据残留巡检（只读）
│  └─ ci_run.sh              # 本地一键执行：预检 → pytest → 残留
├─ docs/                     # 用例清单、对比、加固评估、历史归档
└─ reports/                  # 报告与失败现场（运行时生成，不入库）
```

分层约定（`tests/` 三不）：

- 不直接 `import requests`，接口调用走 `pages.api.ApiSession`；
- 不写 SQL 字符串、不 `from utils.db import`，查询走 `utils.queries`（`Q.*`）、造数/清理走 `utils.seed`（`S.*`）；
- 不裸写定位器与页面操作，交互走 `pages/` 页面对象。

## 环境与安装

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
```

数据库口令按优先级取：`DB_PASSWORD` 环境变量 → 工程根或上级目录 `.db_password` 文件。
其余配置可复制 `.env.example` 为 `.env` 修改。管理员/H5 账号默认值与本地开发环境一致，CI 用 Secrets 或 `.env` 覆盖，不要把真实口令写进仓库。

## 运行

以下命令在仓库 `02-ui-automation/` 目录下执行（`cd 02-ui-automation`）。

```bash
# 全量（顺序，约 3.5 分钟）
python -m pytest tests

# 单文件 / 单用例
python -m pytest tests/test_main_chain.py
python -m pytest tests/test_main_chain.py::test_order_to_signoff_main_chain

# 按标记（smoke = 登录 + 主链，CI 快速冒烟）
python -m pytest -m smoke

# 一键：预检 → 全量 → 残留巡检（CI 与本地通用）
DB_PASSWORD=... bash scripts/ci_run.sh

# 也可以先手动自检
python scripts/preflight.py
```

需要指定数据库口令时（Windows Git Bash）：

```bash
export DB_PASSWORD=$(grep -E '^spring.datasource.password=' \
  "D:/pc/Documents/WorkBuddy-apply/coldchain-portfolio/03-source-code/config/application.properties" \
  | cut -d= -f2-)
```

## 夹具、登录态与会话复用

| 夹具 | 说明 |
|---|---|
| `admin_state` / `viewer_state` | session 级各登录一次，storage_state 落 `.auth/*.json` |
| `admin_page` / `viewer_page` | 复用对应 storage_state 新建独立 context，每用例隔离 |
| `anon_page` | 未登录页面（登录/注册/未授权测试） |
| `h5_page` | 430×930 移动视口 H5 页面 |
| `h5_pages` | 工厂夹具：一条用例内按需开多个 H5 角色独立会话 |
| `fresh_page` | 工厂夹具：需要全新未登录会话或重新登录时使用（如权限变更后重登），夹具统一关闭 context |
| `driver_credentials` / `supplier_credentials` | H5 账号常量元组（避免用例重复读 env） |

失败现场自动留存：用例失败时对当前所有活跃页面截图（full_page），并收集 `console` / `pageerror` / `requestfailed` 日志，写入 `reports/artifacts/<用例>/`，同时内嵌到 `reports/report.html` 对应失败项中。

## 稳定性机制

- **失败重试**：默认 `--reruns 1 --reruns-delay 1`（可在命令行覆盖，如 `--reruns 0` 看真实失败）。
- **用例硬超时**：`--timeout=300`（thread 模式），防止页面/调度器等待卡死；超时关单用例最长等待 80s，留有余量。
- **显式等待**：页面对象只使用断言/等待 API，不写固定 `sleep`（调度器等待除外）。
- **测试数据自清**：所有造数带 `PW` 前缀，用例 `finally` 调 `utils.seed` 清理；`scripts/check_residue.py` 跑后巡检 23 个关键列应为 0。
- **重复可跑**：夹具用 `PW` 前缀 + uuid 生成唯一编号，同一环境可连续重复执行。

## 报告与产物

| 路径 | 内容 |
|---|---|
| `reports/report.html` | pytest-html 自包含报告（含环境元数据、失败截图、浏览器日志） |
| `reports/junit.xml` | JUnit XML，供 CI / 测试平台消费 |
| `reports/run-summary.json` | 最近一次运行摘要（通过/失败/跳过/重试数、耗时、worker 数） |
| `reports/artifacts/<用例>/` | 失败页面截图 PNG、浏览器日志、页面 URL 元信息 |
| `reports/playwright-artifacts/` | pytest-playwright 的 tracing / 默认页面截图产物 |
| `reports/run.log` | `scripts/ci_run.sh` 的输出日志（CI 用） |

## 并行执行

已安装 `pytest-xdist`，默认**不开**并行（共享单库，顺序执行最稳）。需要加速时可显式启用（按文件分组）：

```bash
python -m pytest tests -n 2 --dist loadfile
```

注意：
- 本工程共用一套 MySQL 与固定种子数据，部分用例依赖全局计数/统计口径，并发下存在互相干扰风险；
- 实测 17 条独立子集 `-n 2 --dist loadfile` 全绿（12.60s）；全量 162 条第一次 `-n 2` 161 passed / 104.83s，第二次 161 passed / 1 failed（`test_dashboard_cards_and_order_trend_match_db` 趋势计数被并发造数影响）；
- 因此**全量默认顺序执行**（约 3.5 分钟），CI 也走顺序；仅对互相独立的只读/CRUD 子集使用 `-n`。

## CI

由仓库既有 CI 驱动，本目录不再单独维护 workflow 模板：

- `.github/workflows/ci.yml` → `ui-nightly`（每天 02:17 北京时间 / UTC 18:17 定时，避开整点拥塞 + 手动 `workflow_dispatch`）：从零建库 → 起服务 → `03-source-code/ci/pipeline.sh --fresh --ui-all`（全量 162 条）或 `--ui-case=<用例名>`（`pytest -k` 定点复跑）。
- `03-source-code/ci/pipeline.sh` 的「UI 回归（Playwright）」步骤：`--ui-all` 全量、`--ui-case` 定点；push 的 `pipeline` job 传 `--skip-ui`，本地不带参数默认 fresh 从零建库 + `-m smoke`（登录 + 主链）。跑完自动执行 `scripts/check_residue.py`。CI 隔离口径：端口 8085、库 `transport_ui_nightly`。
- CI 环境：`pip install -r requirements.txt`、`python -m playwright install --with-deps chromium`、安装中文字体；产物上传 `02-ui-automation/reports/`（HTML 报告、JUnit XML、摘要、失败截图与日志）。

## 扩展新用例

1. 页面定位/动作加到 `pages/backend/*.py` 或 `pages/h5.py`；通用交互放 `BackendPage`。
2. 只读查询加到 `utils/queries.py`，造数与清理加到 `utils/seed.py`，命名保持业务语义。
3. 用例只调页面对象与 `Q.*` / `S.*`，造数带 `PW` 前缀并在 `finally` 清理。
4. 运行：
   ```bash
   python -m pytest tests/test_xxx.py
   python scripts/check_residue.py
   ```
