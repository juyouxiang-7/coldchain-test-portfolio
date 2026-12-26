# Selenium vs Playwright 实测对比（同源 18 条用例）

> **2026-12-26 状态**：Selenium 118 条工程已从仓库 `02-ui-automation/` 撤下，现由 Playwright 162 条工程接管（同一目录，CI `ui-nightly` 已切换）。本文数字保留为切换前的历史对比快照。
>
> 数据来源：2026-12-25 23:10–23:20 实测，同一台开发机、同一被测服务（`localhost:8084`，同一 jar）、同一 MySQL `transport_db`。
> 用例选取：`playwright-ui-test-list.md` §6「原 18 条冒烟选型」的 1:1 映射（后台登录/退出、H5 三角色登录、分页、采购/任务/报关主链、H5 下单、权限三类）。
> 每侧均逐条按 node id 串行执行，均 18/18 通过。

## 1. 环境与口径

| 项 | Selenium（`02-ui-automation`） | Playwright（`playwright-smoke`） |
|---|---|---|
| 引擎 | selenium 4.55.0 + Chrome 158.0.8127.89（`--headless=new`）+ 本地 chromedriver 158 | playwright 1.66.1 + 自带 Chromium（headless） |
| 测试运行器 | pytest 9.2.0 | pytest |
| 浏览器实例 | `get_driver` 每条用例新起/关闭一个 Chrome | 同一 worker 复用浏览器进程，每个用例独立 context |
| 等待模型 | 显式等待 + `time.sleep` 轮询 | locator 自动等待（事件驱动） |
| 配对口径 | 「原 18 条」Selenium 节点 | §6 映射的 Playwright 节点 |

## 2. 结论数字

| 指标 | Selenium 18 条 | Playwright 18 条 | 差异 |
|---|---:|---:|---|
| 通过率 | 18/18 | 18/18 | 持平 |
| pytest 总耗时（wall） | **292.25s** | **29.05s** | **快 10.06 倍（-90.1%）** |
| junit 用例耗时累计 | 291.94s | 28.58s | 10.22 倍 |
| 单条均值 | 16.22s | 1.59s | 10.2 倍 |
| 中位数 | 6.13s | 0.76s | 8.1 倍 |
| 最快单条 | 3.96s | 0.26s | 15.2 倍 |
| 最慢单条 | 59.77s（报关推进） | 4.08s（任务增删查） | 14.7 倍 |

代码量（同口径仅统计各自工程实际文件）：

| 指标 | Selenium | Playwright | 差异 |
|---|---:|---:|---|
| 对应 18 条测试函数体（含装饰器行） | 273 行（均值 15.2） | 174 行（均值 9.7） | **-36.3%** |
| 全套用例数 | 118 条 | 162 条（2026-12-26 修复 11 条 + 补 12 条 → 114 条，再补 2 条 → 116 条，再转 14 条脚本结论 → 130 条，三轮补充 26 条 → 156 条，四轮抽查补漏 5 条 → 161 条，框架加固新增全 UI 拒单退款 E2E → 162 条） | — |
| 全套代码规模 | 8,732 行（script 5,326 + page 2,647 + base 394 + tools 141 + driver_factory 71 + conftest 92 + config 61） | 9,315 行（tests 4,929 + pages/backend 2,037 + pages 其余 810 + utils 1,203 + conftest 272 + config 64；2026-12-26 分层清理新增 queries.py 约 690 行命名查询；同日框架加固扩展 conftest 失败现场/摘要/夹具，42 个测试文件去重 import 后 tests 减少约 295 行） | **+6.7%** |
| 均摊行数/条 | 74.0 行 | 57.5 行 | -22.3% |

## 3. 逐条耗时对照（秒）

| 原 # | 场景 | Selenium 用例 | Selenium | Playwright 用例 | Playwright | 倍数 |
|---:|---|---|---:|---|---:|---:|
| 1 | 后台登录成功 | `test_bk_login_success` | 4.15 | `test_backend_login_success` | 2.34 | 1.8× |
| 2 | 后台退出 | `test_bk_logout_success` | 3.96 | `test_backend_logout_success` | 0.58 | 6.8× |
| 3 | H5 客户登录 | `test_a2_customer_login_ok` | 4.47 | `test_h5_customer_login_ok` | 0.57 | 7.8× |
| 4 | H5 客户错密码 | `test_a3_customer_login_wrong_pwd` | 4.44 | `test_h5_customer_login_wrong_password` | 0.51 | 8.7× |
| 5 | H5 司机登录 | `test_a4_driver_login` | 4.21 | `test_h5_driver_login` | 0.40 | 10.5× |
| 6 | 采购分页首页 | `test_i1_first_page` | 4.42 | `test_i1_first_page` | 0.82 | 5.4× |
| 7 | 采购分页末页 | `test_i2_last_page` | 4.88 | `test_i2_last_page` | 0.67 | 7.3× |
| 8 | 分页条数切换 | `test_i4_page_size_switch` | 5.84 | `test_i4_page_size_switch` | 0.57 | 10.3× |
| 9 | 采购单增查删 | `test_create_order_success_and_cleanup` | 33.94 | `test_create_order_search_delete` | 3.48 | 9.8× |
| 10 | 采购单改备注 | `test_update_remark_success` | 46.79 | `test_update_remark` | 3.53 | 13.3× |
| 11 | 采购单必填校验 | `test_create_order_missing_required` | 17.48 | `test_create_order_missing_required` | 0.40 | 43.7× |
| 12 | 运输任务增查删 | `test_create_task_success_and_cleanup` | 26.86 | `test_create_task_search_delete` | 4.08 | 6.6× |
| 13 | 报关单增查删 | `test_create_search_delete_closed_loop` | 46.11 | `test_customs_create_search_delete` | 3.49 | 13.2× |
| 14 | 报关状态推进 | `test_status_advance_legal` | 59.77 | `test_customs_status_advance` | 3.62 | 16.5× |
| 15 | H5 客户下单 | `test_b2_submit_order_ok` | 5.15 | `test_h5_submit_order_ok` | 0.76 | 6.8× |
| 16 | 只读角色写按钮禁用 | `test_g1_write_buttons_disabled` | 6.69 | `test_g1_write_buttons_disabled` | 0.67 | 10.0× |
| 17 | 越权拦截提示 | `test_g6_forbidden_write_clear_message` | 6.13 | `test_g6_forbidden_write_message` | 0.26 | 23.6× |
| 18 | 失效会话跳登录 | `test_g5_expired_session_guides_relogin` | 6.66 | `test_g5_expired_session_redirects_login` | 1.84 | 3.6× |

耗时分化解释：
- **登录/只读类**（Selenium 4–7s vs Playwright 0.3–2s）：差值几乎全是「每条新启 Chrome + WebDriver 握手」的固定开销；Playwright 复用浏览器进程只建 context。
- **写操作链**（Selenium 17–60s）：除启动开销外，Selenium 页面对象里多处 `time.sleep` + 显式等待按时间片轮询，每次列表刷新/弹窗/DB 轮询都产生秒级等待；Playwright locator 自动等待在条件满足后立即返回。
- **#11 43.7×** 是前端口校验这条不产生列表刷新的轻量用例：Selenium 仍有固定启动+等待成本，Playwright 0.4s 结束，放大了倍数。

## 4. 选型判断

| 维度 | 判断 |
|---|---|
| 速度 | Playwright 10×；无头批量回归从「近 5 分钟跑 18 条」变「30 秒跑完 18 条」，全量 161 条约 3 分钟 |
| 稳定性 | 同源 18 条双方均 0 失败；Playwright 侧全量 102 条 0 failed（91 passed + 11 xfailed 产品缺陷）；2026-12-26 修复 11 条 + 补充 12 条后 114 条 114 passed / 111.71s，再补 2 条行为用例后 116 条 116 passed / 113.23s，再把 08-脚本 已执行结论转 14 条后 130 条 130 passed / 120.22s，三轮补充 26 条后 156 条 156 passed / 191.98s，四轮抽查补漏 5 条后 **161 条 161 passed / 176.86s** |
| 代码量 | 同功能少写约 36% 测试代码、40% 工程代码；页面对象 + 夹具封装减少重复 |
| 定位与取证 | Playwright 自带 trace/screenshot（失败落盘）与单文件 HTML 报告；Selenium 侧靠自建截图/DOM/日志钩子（见其 `conftest.py`） |
| 覆盖角色 | 两侧都覆盖后台 + H5 三角色；Playwright 额外把接口级越权/幂等/边界纳入同一套 |

**建议**：以 Playwright 作为 UI 自动化主引擎继续演进；Selenium 118 条冻结为存量回归基线（本轮未全量重跑，不能据此说 118 条全部通过），后续只做必要维护，不新增用例。

## 5. 口径限制（避免过度解读）

1. Selenium 侧只跑了对应的 18 条，未跑其余 100 条，因此在「全量失败率」上没有可比数据。
2. 单次采样，未做多轮取均值，也未隔离机器负载；绝对值会漂移，倍数量级稳定。
3. Selenium 仅以 `HEADLESS=true` 运行默认配置，未专门调优其等待策略；两者差异包含「工具模型差异」，不等于两侧测试代码水平差异。
4. 18 条配对是按名称自报的 1:1 映射（见 `playwright-ui-test-list.md` §6），个别用例的断言/数据准备细节不完全等价（如清理方式、前置造数）。

## 6. 复现命令

Selenium（在 `02-ui-automation` 下，服务需已运行在 8084）：

```bash
export DB_PASSWORD=<同 03-source-code/config/application.properties>
export HEADLESS=true
.venv/Scripts/python.exe -m pytest <18 个 node id> -o addopts="-q" --junitxml=sel18.xml
```

Playwright（在 `playwright-smoke` 下）：

```bash
export DB_PASSWORD=<同 03-source-code/config/application.properties>
.venv/Scripts/python.exe -m pytest <18 个 node id> -o addopts="-q" --junitxml=pw18.xml
```

18 组 node id 见本文 §3 与 `playwright-ui-test-list.md` §6。
