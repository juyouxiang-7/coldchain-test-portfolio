# 自动化工程

两套 pytest 工程，各带一个 `run.py` 入口。管的是**能稳定断言**的那部分，管不了的交给 [08-脚本](../08-脚本/) 的探针与手工清单。

代码在仓库根：`01-接口自动化/` 与 `02-UI自动化/`。

| 工程 | 用例 | 手段 | 耗时 |
|---|---|---|---|
| [01-接口自动化](../../01-接口自动化/) | 结项 157 → 现 204 | requests + Excel 驱动 + pymysql 双层断言 | 约 22 秒（6 批分进程） |
| [02-UI自动化](../../02-UI自动化/) | 118 条 / 21 套件 | Selenium + 页面对象模式 | 约 30 分钟 |

执行报告在各自 `report/` 下，按时间戳命名，取最新一份。

## 环境变量

仓库不落明文口令，跑前先设：

```bash
export DB_PASSWORD=你的MySQL口令        # DB 勾稽断言与造数清理
export ADMIN_PASSWORD=管理员口令        # 登录用
export BASE_URL=http://localhost:8084   # 可选，默认 8084
```

Windows 下：`$env:DB_PASSWORD='...'`（PowerShell）、`set DB_PASSWORD=...`（cmd.exe），只对当前窗口生效。长期生效用 `setx`，值是明文，仅限本机开发。

CI 不用手动设：`03-源代码/ci/pipeline.sh` 未取到 `DB_PASSWORD` 时从 `03-源代码/config/application.properties` 读，云端由 `.github/workflows/ci.yml` 从 Secrets 注入。

UI 工程另有 `LOGIN_PASSWORD`（默认取 `ADMIN_PASSWORD`）。`MYSQL_BIN` 只被 `02-UI自动化/script/manual_*.py` 四个手工脚本使用，用于调 mysql 客户端，未设时回落到脚本内写死的安装路径。

## 接口工程

Excel 驱动的用例库 `01-接口自动化/data/测试数据.xlsx`，一批一个 sheet。

```bash
python 01-接口自动化/run.py --check                            # 预检：依赖、服务可达、库可连
python 01-接口自动化/run.py --sheet all                        # 全量 204 条
python 01-接口自动化/run.py --sheet 批A_权限与会话 --report      # 单批 + Markdown 报告
python 01-接口自动化/run.py --sheet 批F_温控回归 --case TC-EXC-008   # 单条调试
python 01-接口自动化/run.py --sheets                           # 只列批次
```

六批：批A 权限与会话（24）、批B 行为确认（34）、批C P0 场景（33）、批D 全量 API（39）、批E REL 矩阵（34）、批F 温控回归（40）。

`--sheet all` 按固定顺序 A→B→C→D→E→F 跑，与 `WORKSHEET=ALL pytest` 共用 `utils/excel_util.SHEET_ORDER`。顺序不能按 Excel 页序：批F 有 40 条 `pre_sql` 造数，排前面会污染后面批次的统计断言。

每批独立子进程，一批挂了不影响后面的；退出码汇总，适合挂 CI。产物在 `report/`：Markdown 报告、按批拆分的 `api_all.批*.xml`（JUnit）、`summary.json`。

## UI 工程

`page/` 元素定位与页面动作，`script/` 用例与断言，`base/` driver 生命周期与公共基建，`script/h5_helper.py` 是 H5 三端共享基建（含 DB 勾稽与造数清理）。

```bash
python 02-UI自动化/run.py --check                # 预检：chromedriver、服务、依赖
python 02-UI自动化/run.py --headless             # 全量，约 30 分钟
python 02-UI自动化/run.py --case test_08         # 单套件
python 02-UI自动化/run.py --headless --md        # 额外出 Markdown 报告
```

顺序：跑用例 → 汇总 → 出报告 → 清测试数据 → 打总结果。造数统一 `UISEED-` 前缀，`finally` 清理，跑完回基线。

## 产物与历史现场

`02-UI自动化/img/` 是 91 张历史失败截图，每个失败过的用例只留最早一张（首次失败现场），重复失败不入库。记录的是「修复前长什么样」，不代表现状。

两套 `report/` 只入库可核对证据：Markdown 报告、JUnit XML、`summary.json`。`allure-report/` 是 7M 静态站、属运行产物，被 `.gitignore` 排除，需要时本地 `allure generate allure-results` 重建。执行日志附件已剔除——里面含完整请求体，会把测试账号口令带进仓库。

## 与 08-脚本 的分工

| | 自动化 | 08-脚本 |
|---|---|---|
| 形态 | pytest 工程，用例化、可重复回归 | 一次性探针与工具，按需手工跑 |
| 管什么 | 业务规则、权限、错误码、页面交互 | 类×规则扫描、状态机探针、并发唯一、数据巡检、造数清理 |
| 何时跑 | 每轮回归、提交前 | 阶段性复核、问题定位、环境体检 |

能固化成用例的，就不留在 08-脚本里当一次性脚本。跑过两轮以上的探针都该升格。
