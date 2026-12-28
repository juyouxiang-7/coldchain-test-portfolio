# 测试管理平台（MeterSphere）

把 654 条用例从 Excel 搬进 MeterSphere：本地 Docker Compose 全栈部署 10 个容器，用官方 11 列模板做转换，导入后逐项核对落库数；另在平台侧补 1 条 BUG-54 对症回归用例（TC-SEC-001），平台内共 655 条。

## 结果

| 项 | 数值 |
|---|---|
| 平台 | MeterSphere v2.10.26-lts，allinone 精简子集（10 容器） |
| 访问 | `http://localhost:8081`，初始账号 `admin` |
| 导入用例 | 654 / 654（最终口径，未漏未重；中途重复导入过一次 1308 条，已清表重导，见踩坑 5） |
| 平台补录 | 1 条 TC-SEC-001（P2，`/业务协同/用户管理`，非静态接口响应头断言，BUG-54 对症回归） |
| 平台当前 | 655 条（654 导入 + 1 条补录；不改 `用例库_654条.xlsx` 与 626 / 654 口径） |
| 模块 | 15 个一级主线 / 77 个模块路径（补录用例挂在已有路径下，模块数不变） |
| 用例等级 | P0 144 / P1 245 / P2 257 / P3 9（含补录 1 条 P2） |
| 标签 | 655 条各带 1 个：654 条为原用例编号（`TC-TEMP-001` 这类），补录 1 条为 `TC-SEC-001`，可反查 |
| 步骤模式 | TEXT（整段文本，无步骤表格） |

注：`用例状态` 655 条统一为「未评审」——该字段模板只接受 `进行中 / 未评审 / 已完成`，原表没有对应信息，统一占位。

![用例库总览](01-用例库总览.png)

![用例详情](02-用例详情.png)

## 为什么做

Excel 管用例到 654 条之后，三件事做不了：执行记录回写、缺陷挂到用例、评审流转。

- 用例编号进「标签」：模板没有编号列，标签是唯一能保住 TC 号的地方，导入后能拿 `TC-TEMP-001` 反查。
- 所属主线 + 所属模块合成两级模块路径（`/温控链路/温度采集`）：进平台后侧边栏自动长成 15 棵一级模块树。
- 优先级直接转「用例等级」：P0~P3 全保留，筛选高危用例不用再翻 Excel。

## 字段映射

源：`04-test-docs/03-测试用例/用例库_654条.xlsx` 的 `总表`（654 行 × 16 列）。目标：MeterSphere 官方功能用例导入模板（11 列）。

| 源列 | 目标列 | 处理 |
|---|---|---|
| 用例标题 | 用例名称 | 原文 |
| 所属主线 + 所属模块 | 所属模块 | 拼成 `/主线/模块` |
| 用例编号 | 标签 | 模板无编号列，放标签保追溯 |
| 前置条件 | 前置条件 | 原文 |
| 操作步骤 | 步骤描述 | 原文（TEXT 模式） |
| 预期结果 | 预期结果 | 原文 |
| 优先级 | 用例等级 | P0~P3 |
| — | 编辑模式 | 固定 `TEXT` |
| — | 用例状态 | 固定 `未评审` |
| — | 责任人 | 固定 `admin` |
| 执行结果 / 实际结果 / 关联缺陷 | — | **丢弃**（导入前约定：平台里只放静态用例资产，不回填执行数据） |

转换脚本：[`convert_cases.py`](convert_cases.py)。跑法：

```bash
python convert_cases.py
# 输出 D:/metersphere/tmp/用例库_654条_metersphere.xlsx（654 行）
```

导入走真实 UI（Playwright 驱动：进入「功能用例 → 导入 → 从 Excel 表格导入测试用例 → 选文件 → 点导入 → 等弹窗关闭），没走接口。为什么会这样：见下节第 4 条。

## 部署踩坑（镜像 `v2.10.26-lts`，Windows + Docker Desktop / WSL2）

| # | 现象 | 根因 | 处置 |
|---|---|---|---|
| 1 | `compose up` 报 `no such file or directory` 找不到挂载目录 | WSL2 下 bind mount 的宿主机路径要写成 `/run/desktop/mnt/host/d/...`，写 `D:/...` 不认 | `.env` 里 `MS_BASE` 改成 VM 视角路径 |
| 2 | minio 起不来 `Only one usage of socket` | 宿主机 9001 已被占用 | 控制台映射改 `19001:9001` |
| 3 | `system-setting` 反复重启，Flyway 报 `version 86 failed` | 挂载进来的 `my.cnf` 权限是 0777，MySQL 判定 world-writable 直接忽略 → `lower_case_table_names` 与预期不一致 | 把 `my.cnf` 直接打进本地镜像 `metersphere-local/mysql:8.0.36`，数据卷改用 Docker managed volume |
| 4 | 网关反序列化 Spring Session 报 `NoClassDefFoundError: jakarta/servlet/...` | Redis 里残留旧会话属性 | 清 `spring:session:*`；API 探测不稳定，改用 Playwright 走真实 UI |
| 5 | 导入后查出 **1308 条**，翻倍 | 脚本反复点「导入」按钮，按钮在导入中会变成「继续导入」 | SQL 清 `custom_field_test_case` / `test_case` / `test_case_node` 后单次重导，并用落库数核对 = 654 |

教训一条：**导入类工具必须有落库数对账**。否则 654 变 1308 在界面列表上第一眼看不出来（分页只看得到前 10 条）。

## 测试计划与缺陷闭环（2026-12-27 建，2026-12-28 补对症用例）

用已有资产在平台里跑了一遍流程：建回归计划 → 关联用例 → 执行 → 提缺陷 → 缺陷挂用例。

| 对象 | 内容 |
|---|---|
| 测试计划 | 结项遗留项回归（BUG-54 缓存头）· 测试阶段 回归测试 · 责任人 admin · 状态 已完成 · 测试进度 100% · 通过率 100% |
| 关联用例 | **TC-SEC-001**（P2，非静态接口响应头断言，ID 100655，2026-12-28 补录，对症）、TC-USER-006（P0，`/user/list` 响应无 password/salt，ID 100496）、TC-REL-097（P2，`/route/list` 与 `/task/list` 数量一致，ID 100212） |
| 执行结果 | 三条都置「通过」 |
| 缺陷 | 编号 100001，BUG-54 列表接口零缓存控制头（`/user/list`、`/task/list`、`/supplier/list`）· P3 · 处理人 admin · 状态 已关闭 · 关联用例 3 条 |

缺陷内容按台账原文搬：现象（三接口无 Cache-Control/Pragma/Expires，改数据后列表需刷新两次）→ 根因（缓存控制只做在静态资源层）→ 修复（`SecurityHeaderFilter` 对非静态请求统一 no-store，白盒 2 例进 CI）→ 验证（`mvn -o test` 91、接口 204/204）。

![测试计划执行](03-测试计划执行.png)

![缺陷-BUG-54](04-缺陷-BUG-54.png)

![缺陷关联用例](05-缺陷关联用例.png)

两点如实说明：

- **原 654 条里没有对症用例，2026-12-28 已在平台侧补录。** BUG-54 断言的是接口响应头，`用例库_654条.xlsx` 里没有一条测这个；BUG-54 又属结项遗留、按规矩不进 626 测试点 / 654 用例口径，所以补录放在平台侧：`TC-SEC-001`（P2，`/业务协同/用户管理`，ID 100655）——请求 `/user/list`、`/task/list`、`/supplier/list`，断言响应头 `Cache-Control: no-store` / `Pragma: no-cache` / `Expires: 0`，并断言响应体不含 `password` / `salt`；已加入回归计划、置通过并挂到 BUG-54。**不改 `用例库_654条.xlsx`**，所以平台 655 条比用例库 654 条多 1 条，多的就是它。
- **缺陷只挂到了用例，没挂到计划。** MeterSphere v2.10 测试计划页签只有「功能测试用例 / 报告统计」，没有计划级缺陷页签，所以计划列表的「缺陷」列显示 0；缺陷侧「用例数」= 3 是真实关联。平台缺陷编号 100001 是自动流水号，和台账编号 BUG-54 的对齐靠标题 + 内容，不靠 ID。

## 已知限制

- 只起了 10 个服务的精简子集。`api-test`、性能测试、报表统计等没起 —— WSL2 默认给到 7.4GB 内存，这些再开就 OOM。
- 「执行结果 / 实际结果 / 关联缺陷」按约定未导入：平台侧记录是空的，真实执行数据仍在 `04-test-docs/04-用例执行/`、`05-BUG闭环/缺陷台账.md`。
- 界面「标签」列按字符截断显示（`TC-TEMP-...`），库里存的是完整编号（`select count(distinct tags)` = 655 = 用例数）。
- 平台只做用例资产化 + 为后续测试计划/缺陷关联留底座，**不与接口自动化的 `pytest` 结果打通**。

## 复现

仓库只放转换脚本和截图，压缩包/部署目录不入库（4.9GB 镜像）。要重搭：

1. 下官方 `metersphere-online-installer-v2.10.26-lts.tar.gz`（`resource.fit2cloud.com` 镜像源，GitHub 下不动）。
2. 按上面踩坑表改 `MS_BASE`、minio 端口、把 `my.cnf` 打进 mysql 镜像、mysql 数据卷用 managed volume。
3. `docker compose` 带 11 个 `-f` 起服务（base + eureka/gateway/system-setting/project-management/test-track/data-streaming/kafka/mysql/redis/minio），等 10 个容器 healthy。
4. `python convert_cases.py` 生成导入文件 → 界面里按模板导入 → 核对 654；2026-12-28 又用同一模板单独导入 1 行 `bug54_reg_case.xlsx`（TC-SEC-001）补对症回归用例 → 核对 655。
