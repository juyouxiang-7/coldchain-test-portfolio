# 自动化工程

两套 pytest 工程：接口工程带 `run.py` 入口（YAML 数据驱动），UI 工程是 Playwright + pytest（直接 `pytest` 运行）。管的是**能稳定断言**的那部分，管不了的交给 [08-脚本](../08-脚本/) 的探针与手工清单。

代码在仓库根：`01-api-automation/` 与 `02-ui-automation/`（2026-12-26 起 UI 为 Playwright 工程，原 Selenium 118 条已撤下，历史文档保留在 `02-ui-automation/docs/`）。

| 工程 | 用例 | 手段 | 耗时 |
|---|---|---|---|
| [01-api-automation](../../01-api-automation/) | 结项 157 → 现 204 | requests + YAML 数据驱动 + pymysql 双层断言 | 约 22 秒（6 批分进程） |
| [02-ui-automation](../../02-ui-automation/) | 162 条 / 52 文件 | Playwright + pytest + 页面对象模式 | 约 3.5 分钟（顺序全量） |

接口工程产物在 `01-api-automation/report/`（按时间戳）；UI 工程产物在 `02-ui-automation/reports/`（运行产物不入库，CI 以 artifact 上传）。

## 环境变量

仓库不落明文口令，跑前先设：

```bash
export DB_PASSWORD=你的MySQL口令        # DB 勾稽断言与造数清理
export ADMIN_PASSWORD=管理员口令        # 登录用
export BASE_URL=http://localhost:8084   # 可选，默认 8084
```

Windows 下：`$env:DB_PASSWORD='...'`（PowerShell）、`set DB_PASSWORD=...`（cmd.exe），只对当前窗口生效。长期生效用 `setx`，值是明文，仅限本机开发。

CI 不用手动设：`03-source-code/ci/pipeline.sh` 未取到 `DB_PASSWORD` 时从 `03-source-code/config/application.properties` 读，云端由 `.github/workflows/ci.yml` 从 Secrets 注入。

UI 工程另有 `LOGIN_PASSWORD`（默认值见 `02-ui-automation/config.py`，CI 由 `Secrets.ADMIN_PASSWORD` 注入）、`DRIVER_*`/`SUPPLIER_*`（与 `db/03-基线数据/seed_test_accounts.sql` 一致）；配置也可走 `02-ui-automation/.env`。原 Selenium 的 `MYSQL_BIN` 手工脚本已随工程撤下。

## 接口工程

YAML 驱动的用例库 `01-api-automation/data/cases/*.yml`，一批一个文件（2026-12-29 从 `data/测试数据.xlsx` 迁来：xlsx 是二进制，git diff 不可读、改一行看不出改了什么；迁移时 6 文件 326 条逐条比对一致，字段说明见 `data/cases/README.md`）。

```bash
python 01-api-automation/run.py --check                            # 预检：依赖、服务可达、库可连、用例表预检
python 01-api-automation/run.py --sheet all                        # 全量 204 条
python 01-api-automation/run.py --sheet 批A_权限与会话 --report      # 单批 + Markdown 报告
python 01-api-automation/run.py --sheet 批F_温控回归 --case TC-EXC-008   # 单条调试
python 01-api-automation/run.py --sheets                           # 只列批次
```

六批：批A 权限与会话（24）、批B 行为确认（34）、批C P0 场景（33）、批D 全量 API（39）、批E REL 矩阵（34）、批F 温控回归（40）。

`--sheet all` 按固定顺序 A→B→C→D→E→F 跑，与 `WORKSHEET=ALL pytest` 共用 `utils/excel_util.SHEET_ORDER`。顺序不能按文件名字典序：批F 有 40 条 `pre_sql` 造数，排前面会污染后面批次的统计断言。

每批独立子进程，一批挂了不影响后面的；退出码汇总，适合挂 CI。产物在 `report/`：Markdown 报告、按批拆分的 `api_all.批*.xml`（JUnit）、`summary.json`。

**用例表预检（`utils/precheck.py`）**：用例是我们手填的，手误有三种——拼写（`form` 写错）、空格（`method` 填成 `' PUT'`）、隐性错（请求头键名拼错但请求照样 200）。`run.py` 体检第 4 步自动调用它，有 ERROR（阻断项）直接 `[FAIL]` 中止、不进 pytest；WARN 只提示不拦。单独看明细：`WORKSHEET=ALL python utils/precheck.py`（只读，不连库不发请求）。

## UI 工程

`pages/` 页面对象（`pages/backend/*.py` 后台页 + `pages/h5.py` H5 页 + `pages/api.py` `ApiSession`），`tests/` 用例（52 文件 / 162 条），`utils/queries.py` 只读查询 / `utils/seed.py` 造数清理（`PW` 前缀）/ `utils/db.py` 底层连接分层；`tests/` 不写 SQL、不裸定位、不直接 `import requests`。

```bash
cd 02-ui-automation
python scripts/preflight.py                      # 预检：服务 200 / DB 表数 / admin 登录
python -m pytest tests                           # 全量 162 条，约 3.5 分钟
python -m pytest tests -m smoke                  # 冒烟：登录 + 主链（pipeline.sh 默认）
python -m pytest tests -k test_backend_login_success   # 定点复跑
python -m pytest tests -m e2e                    # 跨角色端到端
python scripts/check_residue.py                  # PW 残留巡检（23 列，应为 0）
bash scripts/ci_run.sh                           # 预检 → 全量 → 残留
```

环境变量：`BASE_URL`（默认 `http://localhost:8084`）、`DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME`、`LOGIN_*`，支持 `.env`（见 `.env.example`）。默认 `--reruns 1 --timeout=300`；失败自动截图 + 采集浏览器日志落 `reports/artifacts/`，并产出 `reports/report.html`（自包含）、`reports/junit.xml`、`reports/run-summary.json`。

CI：`.github/workflows/ci.yml` 的 `ui-nightly` 调 `03-source-code/ci/pipeline.sh --fresh --ui-all`（全量）/ `--ui-case=<用例名>`（定点）；push 的 `pipeline` job 走 `--skip-ui`。用例清单见 [playwright-ui-test-list.md](../../02-ui-automation/docs/playwright-ui-test-list.md)。

## 历史现场（已撤下）

原 Selenium 118 条 / 21 套件工程（`run.py`、`page/`、`script/`、`img/` 91 张历史失败截图）已于 2026-12-26 撤下，由 Playwright 162 条替换；相关记录保留在 `02-ui-automation/docs/`（`test-summary-UI-2026-11-22.md`、`selenium-vs-playwright-comparison.md` 等）与 git 历史。接口工程的 `report/` 只入库可核对证据（Markdown 报告、JUnit XML、`summary.json`）。

## 与 08-脚本 的分工

| | 自动化 | 08-脚本 |
|---|---|---|
| 形态 | pytest 工程，用例化、可重复回归 | 一次性探针与工具，按需手工跑 |
| 管什么 | 业务规则、权限、错误码、页面交互 | 类×规则扫描、状态机探针、并发唯一、数据巡检、造数清理 |
| 何时跑 | 每轮回归、提交前 | 阶段性复核、问题定位、环境体检 |

能固化成用例的，就不留在 08-脚本里当一次性脚本。跑过两轮以上的探针都该升格。
