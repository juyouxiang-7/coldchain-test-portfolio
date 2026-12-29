# 质量门禁

扫两类自动化测试覆盖不到的问题：**依赖里的已知漏洞**、**仓库里的硬编码凭证**。用例跑得再绿，`pom.xml` 里挂着 RCE 的 logback、配置里躺着数据库 root 口令，该出的事一样出。

## 目录

| 文件 | 作用 |
|---|---|
| `run-scan.sh` | 一键编排，出汇总报告 |
| `scan_deps.py` | 依赖漏洞（Maven + PyPI → OSV） |
| `scan_secrets.py` | 硬编码凭证（工作区 / 暂存区 / git 全历史） |
| `rules/dep-baseline.json` | 存量漏洞基线，门禁只拦基线之外的新增 |
| `rules/allowlist.txt` | 凭证白名单，每条必须写原因 |
| `out/` | 报告产物，已 gitignore |

## 怎么跑

```bash
# 常规：依赖 + 工作区凭证
bash 05-quality-gate/run-scan.sh

# 加上 git 全历史凭证扫描（发版前、公开仓库前必跑）
bash 05-quality-gate/run-scan.sh --history

# 只查凭证（没网、没 Maven 时）
bash 05-quality-gate/run-scan.sh --skip-deps

# 本机代理环境证书链不完整时
bash 05-quality-gate/run-scan.sh --insecure
```

单独用某个扫描器：

```bash
# 只查这次要提交的东西，适合挂 pre-commit
python 05-quality-gate/scan_secrets.py --staged

# 单查某类规则、输出 JSON 给别的系统消费
python 05-quality-gate/scan_deps.py --json out/deps.json --insecure
```

退出码统一：`0` 通过 / `1` 有阻断项 / `2` 执行出错。

## 依赖漏洞：为什么用 OSV

`dependency-check` 要下载整套 NVD 数据库，首次跑十几分钟到半小时，内网常直接卡死；且只覆盖 Java。本项目 Java 和 Python 各一半，需要一套统一判定。OSV（osv.dev）聚合 GHSA / CVE / PyPA / RustSec，有批量查询接口，55 个依赖一轮查完。代价是没有离线库，每次联网，靠 `out/osv-cache.json` 缓存漏洞详情：首跑 2 分半（114 个漏洞逐个取详情），之后 1.7 秒。

## 门禁策略：基线 + 增量

首扫出 114 个漏洞。若直接挂「HIGH 以上一律阻断」，CI 从第一天就是红的，之后所有人习惯性忽略红色 —— 门禁死了比没有更糟。所以用**基线棘轮**：

- `rules/dep-baseline.json` 记下当前存量漏洞，每条含包名、版本、等级、修复性质
- 每次扫描只拦「基线里没有的」新增项
- 修掉一条就从基线删一条，基线只降不升

升级依赖后重新登记：

```bash
python 05-quality-gate/scan_deps.py --insecure --write-baseline 05-quality-gate/rules/dep-baseline.json
```

## 修复代价分级

扫描器把每个漏洞的修复版本按「修起来多贵」分四档：

| 分级 | 含义 | 处置 |
|---|---|---|
| 补丁升级 | 同 minor，改版本号就行 | 可以直接修 |
| 次版本升级 | 同 major 升 minor，通常兼容 | 回归一轮再上 |
| 跨大版本·破坏性 | 跨 major，有破坏性变更 | 走技术改造评审 |
| 无修复版本 | 上游没出修复 | 只能规避或等 |

例：`spring-boot:2.6.13` 有 2 个 HIGH，OSV 只给「含修复的最早版本是 3.3.11」，不告诉你 2.6 到 3.x 是 **javax → jakarta 全量迁移**。报告直接写「建议升级到 3.3.11」等于给一条执行不了的结论；分级之后评审会上看到的是「这个排下个迭代、那个直接改版本号」。

## 硬编码凭证：为什么自研而不是上 gitleaks

两个具体问题：**要抓的历史形态特定** —— 本项目曾 15 个测试脚本硬编码库口令，写法三种（`password="xxx"`、`DB_PASSWORD = "xxx"`、`mysql -p口令`），通用规则抓不全第三种；**要能零依赖跑** —— 装 Go 二进制在受限环境是额外门槛。

`scan_secrets.py` 12 条规则，`MYSQL-CLI-PWD` 专咬「mysql 命令行里直接跟明文口令」，必须区分 `-p` 后面跟什么：

- 空格 → mysql 交互式提示输入，**合法**
- 变量引用或引号包起来的变量 → 走环境变量，**合法**
- 反引号 → 文档里的行内代码引用，**合法**
- 紧贴一段明文 → 真·明文，**命中**

第一版写成「`-p` 后面跟什么都算」，把文档里 9 处「`-p` 后接库名」全报成高危。误报比漏报更伤门禁的可信度。

三条硬性约定：

- **命中内容一律掩码输出**。报告会进仓库、会被截图、会被发到群里，不能二次泄露。
- **白名单必须写原因**。`rules/allowlist.txt` 第三列空着的不收 —— 没原因的白名单等于把门禁关掉。
- **三种扫描模式分开**。`--staged` 给 pre-commit，`--worktree` 给日常，`--history` 给发版前。历史扫描慢且会挖出陈年旧账，不该挡在每次提交的路径上。

## 当前结论（2026-12-01 首次接入）

**依赖漏洞**：55 个依赖，114 个漏洞，17 个依赖受影响。

| 维度 | 分布 |
|---|---|
| 严重度 | CRITICAL 11 / HIGH 47 / LOW 13 / 未标注 43 |
| 修复代价 | 补丁 57 / 次版本 29 / 跨大版本 27 / 无解 1 |
| 依赖个数（按首要修复方式） | 补丁 6 / 次版本 6 / 跨大版本 4 / 无解 1 |

可直接修 12 个依赖：logback、snakeyaml、jackson、mysql-connector-j、tomcat-embed、spring-webmvc、spring-security-crypto 等，都是同 major 内的版本升级。需评审 4 个：`spring-boot`、`spring-web`、`spring-context`、`spring-expression` 的修复版本都落在 6.x —— Spring Boot 2.6 已 EOL，安全修复只在 3.x 提供。

**硬编码凭证**：工作区 0 处；git 历史 24 处（12-01 时点；同夜重写历史后为 0，见下文「复查（2026-12-20）」）。

## 第二轮（2026-12-01 晚）：依赖治理 + 口令收敛

### 依赖漏洞：114 → 42

先把能同 major 修的修掉，再给修不了的一条条写清理由。

| 组件 | 升级前 | 升级后 | 说明 |
|---|---|---|---|
| Spring Boot | 2.6.13 | **2.7.18** | 2.6 已 EOL；2.7 是最后支持 Java 8 的线，不用改代码 |
| tomcat-embed-* | 9.0.68 | **9.0.121** | 44 条 CVE，同 major 补丁全修 |
| jackson-* | 2.13.4 | **2.18.11** | 14 条，仍是 2.x，API 兼容 |
| logback-* | 1.2.11 | **1.2.13** | 1.2 线最后一版 |
| snakeyaml | 1.29 | **1.33** | 1.x 最后一版 |
| log4j-api / to-slf4j | 2.17.2 | **2.25.5** | 桥接件，两个必须同版本 |
| mysql-connector-j | 8.0.31 | **8.2.0** | |
| protobuf-java | — | **3.25.5** | mysql 8.2.0 新带进来的传递依赖 |

**一个坑**：`<properties>` 里写 `tomcat.version` 这类覆盖，**只在继承 `spring-boot-starter-parent` 时生效**。本项目为自定义 compiler/surefire/jacoco 没继承 parent，import 进来的 BOM 只读它自己的 properties —— 属性写了等于没写，`mvn dependency:tree` 一看版本纹丝不动。正确做法是落到 `dependencyManagement` 显式声明，**且排在 BOM import 之前**（Maven 取第一条匹配）。

剩 42 条的去向：

| 类别 | 条数 | 处置 |
|---|---|---|
| spring-web / webmvc / context / core / expression / boot | 34 | 只有升 Spring Boot 3.x（Java 17 + jakarta）才有修复版本，登记接受风险 |
| logback-core | 6 | 修复版本在 1.3.x，该线要 slf4j 2.0，与 Boot 2.7 的 1.7 不兼容 |
| spring-security-crypto | 1 | OSV 说的 5.7.16 从未发布，5.7 线已 EOL，无解 |
| snakeyaml | 1 | 2.0 移除了 Boot 2.7 在用的 API，硬升启动失败 |

42 条全部进 `dep-baseline.json`，每条带 `reason`，说清是「上游没出修复」还是「升级代价暂时不划算」。基线不能只是一串 ID，半年后没人分得清「没法修」和「忘了修」。

### 硬编码凭证：整目录开口 → 逐文件

第一版白名单写的是 `01-api-automation/**` 和 `02-ui-automation/**` —— 这两个目录里新增任何明文口令都自动豁免，门禁等于半关着。现在逐文件登记，每个文件写清「这些口令只能登录运行时自建的临时账号」。

同时补 `PWD-BARE`、修 `PWD-LITERAL`：

- **`PWD-LITERAL` 漏 JSON 写法**。旧正则 `password\s*[=:]` 遇 `"password": "xxx"` 失配 —— `password` 后面紧跟收尾引号而不是 `=`/`:`。加 `["']?` 修好。这条漏报是真漏：口令写成 JSON 配置，扫描器一直看不见。
- **新增 `PWD-BARE`（MEDIUM）**。YAML / .properties 里 `password: xxx` 值不带引号，旧规则不认。新规则限定「值以字母开头、6~40 位、整行只有这一项」，避免把 `password: ${DB_PASSWORD}` 报进来。

四条规则用样本验过（`{"password":"..."}` / `password: xxx` / `mysql -p口令` / `${DB_PASSWORD}` 不报）。

- **白名单失效要告警（2026-12-29 补）**。接口用例从 xlsx 迁到 yml 后成了明文，扫描器一次扫出 23 处：其中 12 处是 `utils/convert_cases.py`、`utils/gen_batch_e.py` 搬到 `utils/legacy/` 后，白名单里两条旧路径不再匹配——例外悄悄没了，文件成了"裸奔"状态才被打红。现在每次工作区扫描都会回头对一遍白名单，匹配不到任何文件就 `[WARN] 例外已失效`（不阻断）；同时删掉两条已无命中的旧条目（建表快照、历史迁移），并给 4 个 yml 用例数据逐文件登记（临时账号固定口令 + 负向用例故意错口令）。

### 演示账号口令：收敛到种子数据

原来 `123456` 散在 103 处（01/02 层脚本 + 配置 + 文档）。现在值统一成 `admin123`，BCrypt 哈希写在 `db/03-基线数据/seed_baseline.sql`，文件头列明账号清单并标注「仅演示环境使用，禁止用于生产/客户环境」；代码侧只留两处默认值（`01-api-automation/config/config.py` 的 `DEMO_PASSWORD`、`02-ui-automation/config.py` 的 `LOGIN_PASSWORD`），都能用环境变量覆盖；其余 100+ 处改成引用常量。

口令写进种子数据不等于安全。价值在于让它变成「有主的、环境限定明确的公开约定」，而不是消灭告警。真正让它失效的动作是换掉数据库口令、确认这个口令在任何真实环境都不存在。

### 数据表里的口令：改成占位符

xlsx 是二进制，`scan_secrets.py` 按文本匹配读不到里面的明文。实际结果：`data/测试数据.xlsx` 里 `TC-AUTH-001` 的请求体写死了旧口令，数据库口令一换，这条用例就成了唯一的红灯（401）。（2026-12-29 用例已迁为 `data/cases/*.yml`，xlsx 删了；现在明文进 git 更容易被扫出，所以 `__DEMO_PASSWORD__` 占位符机制照旧保留。）

- 数据表：`"password":"__DEMO_PASSWORD__"`，由 `01-api-automation/analyse_case.py` 的 `_inject_demo_password()` 组装请求时替换成 `config.DEMO_PASSWORD`
- 用例库（文档性文字）：`"password":"<演示口令>"`，只作说明，不参与执行
- **造数夹具保留明文**：注册/新增用户用的 `Abc12345@` 是「给新账号设的口令」，不是已有账号凭证，改占位符会让用例语义变掉
- 顺带修了日志泄露：`analyse_case.py` 打印请求体时对键名含 `password` 的值打码

## 第三轮（2026-12-10）：让报告本身可信

起因是一次真实故障：CI 里凭证扫描报「执行出错」，退出码 2，屏幕上**一个字都没有**。查下来是 `PATH` 里的 `python3` 指向 Windows 应用商店的空壳占位符（`AppData\Local\Microsoft\WindowsApps\python3.exe`），一执行就退出、不打印任何东西 —— 脚本老实把退出码 2 传出去，于是「环境坏了」看起来像「扫描器崩了」。

### 1. 陈旧报告会冒充新证据

原来每轮直接覆盖报告，中途崩了 `out/` 里留的是上一轮文件，打开看是「通过」，看报告的人不会核对时间戳。现在开跑第一件事清掉 `out/` 下所有上一轮产物（`osv-cache.json` 是网络缓存，保留）。**报告不存在 = 这轮没跑成**。

### 2. 出错必须留下原文

`stderr` 原来混在屏幕输出里，CI 日志一刷就没了。现在重定向到 `out/<检查项>.err`，失败时打印最后 20 行并给出完整路径。`.err` 为空是特殊情况 —— 进程根本没启动，单独提示：

```
[ERR] stderr 是空的 —— 说明 Python 进程根本没启动
      1. 上面打印的 Python 路径是不是那个应用商店占位符
      2. 脚本文件是否存在
      3. 用 PY=... 显式指定解释器再跑一次
```

### 3. 最危险的一种：把故障误报成漏洞

`scan_secrets.py` 用 `1` 表示「有阻断项」。若解释器坏了也返回 `1`，脚本会报「有新命中的高危凭证」—— 假的安全警报会让人去翻根本不存在的口令，翻不到就以为是工具误报，从此不再信这个门禁。现在两道校验：

- 退出码不在 `0/1/2` 范围（`127` 命令找不到、`9009` Windows 找不到程序、崩溃码）→ 判执行错误
- 退出码 `0` 或 `1` 但报告文件没生成 → 判执行错误

### 4. 解释器探测要真探活

候选顺序 `D:/python/python.exe` → `python3` → `python`，每个先跑 `-V`，跑不通就换下一个并说明原因。应用商店占位符状态下的 `python3.exe` 是**存在但不可用**，`command -v` 找得到，只能靠实际执行判断。

### 5. 顺手钉死行尾

本机 `core.autocrlf=true`，`.sh` 检出后带 `\r`，Git Bash 报 `$'\r': command not found`，CI（Linux）上完全正常。新增 `.gitattributes` 把 `.sh` / `.py` 固定为 `eol=lf`。

验证：

| 场景 | 期望 | 实际 |
|---|---|---|
| 正常跑 | 退出 0，不留空 `.err` | 符合 |
| `PY` 指向不存在的路径 | 退出 2，屏幕出现 `No such file or directory` | 符合 |
| `PY` 指向假解释器（返回 1、无报告） | 判执行错误，不报「有漏洞」 | 符合 |
| 重跑 | 上一轮 `deps-report.md` 被清掉 | 符合 |

这一轮的价值不在多查出一个漏洞，而在让人能相信报告：看不出是不是本轮产出的报告，会把「没测」伪装成「测过且通过」。

## 复查（2026-12-20）

对外数字以本节为准；上面 12-01 的首扫与二轮是过程记录，保留不改。

| 项 | 2026-12-20 复查结果 |
|---|---|
| 依赖 | 56 个（Maven 45 / PyPI 11） |
| 漏洞命中 | 46 条：CRITICAL 4 / HIGH 15 / MEDIUM 18 / LOW 9；全部在基线（46 条），新增 0，结论通过 |
| 基线变化 | 42 → 43：新披露 `GHSA-549f-4rpc-3rw9`（CVE-2026-59281，spring-web 5.3.31，GitHub review 2026-12-03，中危）登记入基线；reason：需服务端用 `Errors.getFieldErrors()/getFieldError()` 渲染字段错误到 HTML 才可触发，本项目全为 `@RestController` JSON + 静态前端，无调用路径；修复仅 7.0.9（5.3 线企业支持版 5.3.50），Java 8 目标不可达，随 Spring 3.x 迁移处理 |
| 基线变化（12-24） | 43 → 46：OSV 12-22/12-23 新收录 3 条（含 2 CRITICAL + 1 HIGH），全部为 Spring 5.3 / Boot 2.7 存量在途公告、Java 8 线无修复版本，经可达性分析均无触发路径后登记，明细见下方补记（2026-12-24） |
| 等级映射 | `scan_deps.py` 加 `MODERATE → MEDIUM` 归一；基线 17 条 UNKNOWN 同步改 MEDIUM（阈值仍是 ≥HIGH 才阻断，结论不变） |
| 硬编码凭证 | 工作区 0 处；git 历史 **0 处**（`--history` 实测；24 处旧账 12-01 已重写清除） |

### 补记（2026-12-22）

- **新披露阻断漏洞**：OSV 12-22 收录 `GHSA-hjgg-fgrg-v37h`（CRITICAL，Apache Tomcat RewriteValve 规则匹配不终止），命中 `tomcat-embed-core:9.0.121`，CI 502 门禁因此红。处置：`pom.xml` 的 `tomcat.version` 9.0.121 → **9.0.124**（同 9.0.x 补丁升级，修复版本）；重扫命中回到 **43 条 = 基线**，新增 0，通过。基线未动。
- **修扫描器两处解析缺陷（会假通过）**：`scan_deps.py` 读 `target/deps.txt` 时 —— ① 本机 mvn 输出的 ANSI 颜色码导致行尾匹配失败；② Maven 3.9 在行尾追加 `-- module xxx [auto]`，原正则锚定 `$` 匹配不上。两处叠加时解析出 **Maven 0 个依赖**，只剩 PyPI 11 个，门禁显示「通过」但 Java 侧根本没查。已剥颜色码并把正则改为匹配到 scope 即可。`run-scan.sh` 导出依赖清单加 `-B` 禁色；退出码 1 且 stderr 空时改为提示「命中阻断项」而非「Python 进程没启动」（1 是合法退出码）。

### 补记（2026-12-24）

- **CI 门禁再次被新公告打红（非回归）**：12-23 22:37 UTC 的 quality-gate 命中 46 条 = 基线 43 + 新增 3，退出码 1。时间线：本地 12-22 21:52 CST 扫出 43 条=基线；OSV 随后更新 `GHSA-qrf8-rpgm-gx6r`（modified 12-22 23:00Z）、`GHSA-96vf-qc2m-7q49`（12-23 21:45Z）、`GHSA-cqhh-73qg-8434`（12-23 22:00Z），CI 在 22:37Z 开跑，全部落在窗口内。三条均为 Java 8 线（Boot 2.7.18 / Spring 5.3.31）无修复版本：qrf8 修复仅 Boot 4.0.10/4.1.3；96vf 与 cqhh 在 5.3 线 last_affected 5.3.39、修在 7.0.9。可达性：qrf8 需 SecurityFilterChain/授权匹配器（项目只有 spring-security-crypto）；96vf 需 POJO 表单/List 绑定（项目全为 `@RequestParam` 标量 + `@RequestBody` JSON）；cqhh 需函数式 RouterFunctions + SSE（全仓 0 处）。处置：3 条登记入 `rules/dep-baseline.json`（基线 43→46），不升级版本；根因是 Spring Boot 2.7 / Spring 5.3 已 EOL，OSV 每新增一条都会命中，后续同类失败属于预期，除非启动 Spring Boot 3.x + Java 17 迁移。

## 已知问题

**扫描器不读二进制文件。** `scan_secrets.py` 只按文本匹配，xlsx/docx/pdf/jar 里的明文看不到。这类文件靠规范约束：数据表只允许 `__DEMO_PASSWORD__` 占位符，文档只允许写 `<演示口令>`。要覆盖二进制得另配 `strings | grep` 或专业工具。

**历史明文口令已清理（2026-12-01 夜）。** `git filter-branch` 重写全部提交后强推，`git log -p --all | grep -c <旧口令>` 现在是 0，备份留在仓库外的 bundle 里。但清历史 ≠ 口令作废：GitHub 上的旧对象仍可能通过 SHA 直链访问，真正让泄露失效的动作是改掉口令本身 —— 数据库 root 口令已换，这是本轮唯一有实际安全收益的动作。

**Spring Boot 2.6 → 2.7.18 已升，剩 34 条要 3.x。** 2.7 是 Java 8 的最后一条线，再往上就是 Java 17 + `javax.*` → `jakarta.*` 全量迁移。已记入技术债，不是测试岗能单方面决定的。

**GHSA 的 `MODERATE` 曾整批掉成 UNKNOWN（2026-12-20 修）。** GHSA 等级词表是 LOW / MODERATE / HIGH / CRITICAL，没有 MEDIUM；`severity_of()` 原先把不认识的 `MODERATE` 落到 UNKNOWN，12-01 基线里 17 条「未标注」实为中危。现已加 `MODERATE → MEDIUM` 归一，基线同步（当前 46 条：CRITICAL 4 / HIGH 15 / MEDIUM 18 / LOW 9，UNKNOWN 0）。

## 在企业里对应什么

| 这里的做法 | 企业里的对应物 |
|---|---|
| `scan_deps.py` + OSV | Snyk / Mend / Nexus IQ / GitHub Dependabot |
| `scan_secrets.py` | gitleaks / trufflehog / GitHub Secret Scanning / 内部扫描平台 |
| `dep-baseline.json` 棘轮 | 安全平台的「存量豁免 + 增量卡口」，也叫 vulnerability debt |
| `allowlist.txt` 写原因 | 例外审批流，每条带责任人和到期日 |
| CI 里的 quality-gate job | 研发流水线的安全卡点（quality gate / security gate） |

企业版多的是资产关联（漏洞影响的接口有没有对外）、可达性分析（漏洞代码在不在调用链上）、到期自动复审，判定逻辑是同一套。
