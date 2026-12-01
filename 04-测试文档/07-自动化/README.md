# 自动化工程

两套 pytest 工程，各带一个 `run.py` 统一入口。它们管的是**可以稳定断言**的那部分，管不了的交给了 [08-脚本](../08-脚本/) 里的专项探针和手工清单。

> 自动化代码已按仓库结构拆到根目录：[`01-接口自动化`](../../01-接口自动化/) 与 [`02-UI自动化`](../../02-UI自动化/)。
> 下方命令里的路径均按新结构书写。

| 工程 | 用例 | 手段 | 耗时 | 报告 |
|---|---|---|---|---|
| [01-接口自动化](../../01-接口自动化/) | 157 条 | requests + Excel 驱动 + pymysql 双层断言 | 约 16 秒 | [执行报告](../../01-接口自动化/report/接口自动化执行报告_20261128_1855.md) |
| [02-UI自动化](../../02-UI自动化/) | 118 条 / 21 套件 | Selenium + 页面对象模式 | 约 30 分钟 | [执行报告](../../02-UI自动化/report/UI自动化执行报告_20261128_1939.md) |

## 环境变量

仓库里不落明文口令，跑之前先设：

```bash
export DB_PASSWORD=你的MySQL口令        # DB 勾稽断言与造数清理要用
export ADMIN_PASSWORD=管理员口令        # 登录用，未设时回落到演示库默认口令
export BASE_URL=http://localhost:8084   # 可选，默认就是 8084
```

Windows 下等价写法（只对当前窗口生效，关掉即失效）：

```powershell
$env:DB_PASSWORD='你的MySQL口令'        # PowerShell
```
```bat
set DB_PASSWORD=你的MySQL口令           :: cmd.exe
```

想长期生效：`setx DB_PASSWORD "口令"`（写入用户环境变量，需新开窗口才读到；值是明文，仅限本机开发）。
CI 里不用手动设：`03-源代码/ci/pipeline.sh` 会在未提供 `DB_PASSWORD` 时从
`03-源代码/config/application.properties` 读，云端则由 `.github/workflows/ci.yml`
从 Secrets 注入。

UI 工程另有 `LOGIN_PASSWORD`（默认取 `ADMIN_PASSWORD`）。`MYSQL_BIN` 指定 mysql 客户端路径，`ALLURE_BIN` 指定 allure 可执行文件，两者未设时都用 PATH 里的同名命令。

## 接口工程

Excel 驱动的用例库（`01-接口自动化/data/测试数据.xlsx`），按批存放，每批一个 sheet。

```bash
python 01-接口自动化/run.py --check              # 预检：依赖、服务可达、库可连
python 01-接口自动化/run.py --suite all          # 跑全部 5 批
python 01-接口自动化/run.py --suite api          # 只跑批D 全量 API
python 01-接口自动化/run.py --sheet 批A_权限与会话 --report
python 01-接口自动化/run.py --case API-AUTH-001  # 单条调试
```

五批分别是：批A 权限与会话（24）、批B 行为确认（34）、批C P0 场景（33）、批D 全量 API（39）、批E REL 矩阵（27）。

每批在独立子进程里跑，一批挂了不影响后面的；退出码汇总，适合挂 CI。入库的产物是 `report/` 下三件证据：Markdown 执行报告、5 个 `api_all.批*.xml`（JUnit 格式）、`summary.json`。

## UI 工程

Selenium 页面对象模式：`page/` 存元素定位与页面动作，`script/` 存用例与断言，`base/` 是 driver 生命周期与公共基建，`script/h5_helper.py` 是 H5 三端的共享基建（含 DB 勾稽与造数清理）。

```bash
python 02-UI自动化/run.py --check                # 预检：chromedriver、服务、依赖
python 02-UI自动化/run.py --headless             # 全量（约 30 分钟）
python 02-UI自动化/run.py --case test_08         # 单套件
python 02-UI自动化/run.py --headless --md        # 额外生成 Markdown 报告
```

`run.py` 的顺序是：跑用例 → 汇总 → 出报告 → 清理测试数据 → 打总结果。造数统一带 `UISEED-` 前缀，`finally` 里清理，跑完回基线。

## 产物与历史现场

`UI/img/` 里是 91 张历史失败截图——每个失败过的用例只留最早一张（首次失败现场），同用例的重复失败不入库，索引见 [截图索引](../../02-UI自动化/img/README.md)。这些图记录的是「修复之前长什么样」，**不代表现状**：当前 118 条已全绿。

两套工程 `report/` 下**只入库可核对的证据**：Markdown 执行报告、JUnit XML、`summary.json`。`allure-report/` 是 7M 的静态站、属运行产物，被 `.gitignore` 排除，需要时本地 `allure generate allure-results` 重建。执行日志类附件已剔除，因为这些附件里含完整请求体，会把测试账号口令带进仓库。

## 与 08-脚本 的分工

| | 07-自动化 | 08-脚本 |
|---|---|---|
| 形态 | pytest 工程，用例化、可重复回归 | 一次性探针与工具，按需手工跑 |
| 管什么 | 业务规则、权限、错误码、页面交互 | 类×规则一致性扫描、状态机探针、并发唯一、数据巡检、造数清理 |
| 何时跑 | 每轮回归、提交前 | 阶段性复核、问题定位、环境体检 |

一个经验：**能在 07 里固化成用例的，就不要留在 08 里当一次性脚本**。08 里那些跑了两轮以上的探针，都该升格。
