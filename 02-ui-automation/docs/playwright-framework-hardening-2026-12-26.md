# Playwright 自动化框架评估与加固（2026-12-26）

> 工程：`02-ui-automation/`（2026-12-26 由 `D:\py_all_project\playwright-smoke` 迁入仓库，替换原 Selenium 工程；CI 接入 `ci.yml` 的 `ui-nightly`）
> 范围：盘点框架缺口 → 按优先级补齐 → 全量回归验证；目标是在不破坏既有用例的前提下提升完整性、稳定性与可维护性。
> 结论：**162 passed / 0 failed**（顺序全量 205.58s），数据残留 0；既有 161 条全部保留通过，新增 1 条全 UI 端到端用例。

## 一、改造前缺口

| 维度 | 现状问题 | 风险 |
|---|---|---|
| 目录与配置 | 无 README/.env 模板/CI 配置；`pytest.ini` 仅 4 行，无标记、无超时；`config.py` 只读环境变量 | 新人上手靠口传；配置散落；CI 无法直接复用 |
| 环境变量与数据 | 无 `.env` 加载；无运行前自检；数据清理靠人工跑 SQL/脚本；无残留自动巡检 | 跑错库或漏清理难发现 |
| 页面对象与夹具 | 夹具较完整，但两处用例直接 `browser.new_context` + 手写关闭；42 个测试文件存在重复 import 块；`conftest` 登录逻辑裸写定位器 | 夹具泄漏风险、维护噪声大、分层约定被局部绕过 |
| 稳定性 | 无失败重试、无单测硬超时；仅依赖 Playwright 默认的失败截图（自定义 context 不保证）；无浏览器 console/pageerror 日志留存 | 偶发失败无法自愈；失败现场信息不足；挂死用例会拖垮整轮 |
| 报告与日志 | 只有 `report.html`；无 JUnit XML、无运行摘要；报告无环境元数据 | CI 无法消费结果，排障缺耗时/重试信息 |
| 并行 | 未安装/未验证 xdist | 全量 ~3.5 分钟，无法按需加速 |
| CI | 无 CI 脚本与工作流模板 | 只能人工本地执行 |
| 登录与会话 | admin/viewer session 级复用已具备，但登录夹具未走页面对象；无统一“全新会话/重新登录”夹具 | 用例自行建 context 难复用、易忘记关闭 |
| 端到端用例 | 已有主链（C→B→供应商→通关→司机→签收）与异常闭环，但缺少“支付后拒单退款”全 UI 端到端；E2E 无标记 | 关键业务链路的 UI 组合覆盖仍有一处空白 |

## 二、改进优先级与落地

### P0（稳定性/可排障，先做）

1. **失败重试 + 超时**：`pytest-rerunfailures` 默认 `--reruns 1 --reruns-delay 1`；`pytest-timeout` `--timeout=300 --timeout-method=thread`（超时关单用例最长等待 80s，留足余量）。
2. **失败现场留存**：`conftest.py` 在 `pytest_runtest_makereport` 中收集当前用例所有活跃页面，失败时自动截图（full_page）+ 采集 `console` / `pageerror` / `requestfailed` 日志，写 `reports/artifacts/<用例>/`（png/log/meta.txt）并内嵌到 `reports/report.html`。
3. **环境与数据自检**：新增 `scripts/preflight.py`（服务可达、DB 可连且表数正常、管理员可登录）与 `scripts/check_residue.py`（23 个关键列 `PW` 前缀残留巡检，只读；`left(col,2)` 规避 pymysql `%` 占位符坑）。

### P1（规范与可维护性）

4. **配置规范**：`config.py` 支持 `.env`（环境变量优先，不覆盖既有值）、报告/产物目录常量；新增 `.env.example`、`.gitignore`、`README.md`（目录、命令、标记、报告、并行、CI、扩展规范）。
5. **夹具收敛**：`_login_and_save` 改走 `LoginPage` 页面对象；新增 `fresh_page` 工厂夹具统一创建/关闭临时会话；新增 `driver_credentials` / `supplier_credentials` 复用账号常量；`pytest_permission.py`、`test_perm_dispatcher.py` 不再手写 `browser.new_context`。
6. **清理重复导入**：42 个测试文件的重复 import 块去重（AST 校验），用例数不变、编译通过。
7. **测试数据**：新增只读查询 `supplier1_on_sale_goods` 供新 E2E 选品；`tests` 继续遵守“不写 SQL、不裸定位、不直接 requests”。

### P2（报告/并行/CI/E2E）

8. **报告体系**：`pytest.ini` 增加 `--junitxml=reports/junit.xml`、`--strict-markers`、标记定义（`smoke/e2e/ui/api/slow`）；`conftest.py` 注入 pytest-html 环境元数据，并写 `reports/run-summary.json`（通过/失败/跳过/重试数、耗时、worker 数）。
9. **并行能力**：引入 `pytest-xdist`，默认保持顺序；实测见下节。结论：**子集可并行、全量不建议默认并行**（共享单库与全局统计口径存在竞态）。
10. **CI 支持**：`scripts/ci_run.sh`（预检 → pytest → 残留巡检 → `reports/run.log`，透传 pytest 参数）。当日本工程位于仓库外时仅产出过独立 workflow 模板；2026-12-26 迁入仓库后由既有 `.github/workflows/ci.yml` 的 `ui-nightly` 与 `03-source-code/ci/pipeline.sh` 接管（独立模板已废弃）。
11. **E2E 补齐**：新增 `tests/test_e2e_purchase_reject_refund.py::test_purchase_reject_refund_ui_chain`（C 端 H5 下单+支付 → 后台确认 → 供应商 H5 拒单 → 退款/取消/任务作废/库存归还），并给主链、异常闭环、新用例打 `@pytest.mark.e2e`，登录冒烟与主链打 `@pytest.mark.smoke`。

## 三、文件改动清单

- 新增：`README.md`、`.env.example`、`.gitignore`、`scripts/preflight.py`、`scripts/check_residue.py`、`scripts/ci_run.sh`、`tests/test_e2e_purchase_reject_refund.py`
- 修改：`config.py`（.env/报告目录）、`conftest.py`（失败现场/元数据/摘要/新夹具/登录走 PO）、`pytest.ini`（重试/超时/标记/junit/输出目录）、`requirements.txt`（锁定 xdist/rerunfailures/timeout/execnet）、42 个测试文件去重 import、`test_permission.py`/`test_perm_dispatcher.py`/`test_main_chain.py`/`test_login.py`/`test_exception.py`（夹具/标记）、`utils/queries.py`（+1 查询）

## 四、验证结果

| 验证项 | 结果 |
|---|---|
| 顺序全量回归 | **162 passed / 0 failed**，205.58s（`reports/run-summary.json`：passed=162, failed=0, rerun=0） |
| 既有用例回归 | 原 161 条全部通过，无用例被删改断言（仅去重 import / 权限两用例改夹具 / 个别加标记） |
| 失败重试与现场留存探针 | 临时用例故意失败（页面 `console.error`）：`rerun=1, failed=1`；生成 `reports/artifacts/.../admin-1.png`、`admin-1.log`（含 `probe-boom`）、`meta.txt`；报告内嵌截图与日志（probe 临时文件已清理） |
| 预检脚本 | `PREFLIGHT: OK`（服务 200 / DB 27 表 / admin 登录成功） |
| 数据残留 | 多轮全量/并行/新用例后 `RESIDUE TOTAL: 0 (23 columns checked)` |
| 并行子集 | `test_login + test_goods + test_warehouse + test_node` 共 17 条 `-n 2 --dist loadfile`：17 passed / 12.60s |
| 并行全量（参考） | 第一次 161 passed / 104.83s；第二次（162 条）161 passed / **1 failed**（`test_dashboard_cards_and_order_trend_match_db`，并发造数/删单致全局趋势计数竞态），残留仍为 0 |
| 编译检查 | `python -m compileall` 全部通过；重复 import 残留 0 |

## 五、已知限制与后续建议

1. **并行**：共享 MySQL 下全局统计类断言天然不适合并发；如后续要全量并行，需要按库隔离（每 worker 独立库/独立服务）或把全局统计类用例归入串行组，本轮未做。
2. **trace/video**：自定义 context 的失败现场目前是截图 + 浏览器日志；pytest-playwright 的 tracing 仅覆盖其默认 `page` 夹具。需要时可在 `_new_page` 加 `ctx.tracing.start` 并在失败时落盘（会增大产物体积）。
3. **CI 接入**：2026-12-26 已迁入仓库并替换 Selenium 接入 `ci.yml` 的 `ui-nightly`（`pipeline.sh --fresh --ui-all` / `--ui-case`）；`pipeline` job 仍 `--skip-ui`，UI 全量约 3.5 分钟，后续如需每次提交都跑 UI 可去掉该参数。
4. **凭证**：`config.py` 仍保留本地开发默认口令以保证现网命令零改动；正式 CI 应通过 Secrets / `.env` 覆盖，并考虑移除默认值。
5. **低价值观察项**：此前 4 条未自动化观察项不在本轮范围。
