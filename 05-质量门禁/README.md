# 质量门禁

扫描两类问题：**依赖里的已知漏洞** 和 **仓库里的硬编码凭证**。

这两个是自动化测试覆盖不到的地方 —— 用例跑得再绿，只要 `pom.xml` 里挂着一个有 RCE 的
logback，或者某份配置里躺着数据库 root 口令，系统该出的事一样会出。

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
bash 05-质量门禁/run-scan.sh

# 加上 git 全历史凭证扫描（发版前、公开仓库前必跑）
bash 05-质量门禁/run-scan.sh --history

# 只查凭证（没网、没 Maven 时）
bash 05-质量门禁/run-scan.sh --skip-deps

# 本机代理环境证书链不完整时
bash 05-质量门禁/run-scan.sh --insecure
```

单独用某个扫描器：

```bash
# 只查这次要提交的东西，适合挂 pre-commit
python 05-质量门禁/scan_secrets.py --staged

# 单查某类规则、输出 JSON 给别的系统消费
python 05-质量门禁/scan_deps.py --json out/deps.json --insecure
```

退出码统一：`0` 通过 / `1` 有阻断项 / `2` 执行出错。

## 依赖漏洞：为什么用 OSV 而不是 OWASP dependency-check

`dependency-check` 要下载整套 NVD 数据库，首次跑十几分钟到半小时，内网环境经常直接卡死；
而且它只覆盖 Java。这个项目 Java 和 Python 各一半，需要一套统一的判定。

OSV（osv.dev）是 Google 维护的聚合库，合并了 GHSA / CVE / PyPA / RustSec 等来源，
有批量查询接口 —— 55 个依赖一轮查完。

**代价是没有离线库**，每次要联网。缓解办法是 `out/osv-cache.json` 缓存漏洞详情：
首次跑 2 分半（114 个漏洞逐个取详情），之后 1.7 秒。

## 门禁策略：基线 + 增量，不是"一次清零"

首次扫出来 114 个漏洞。如果直接把"HIGH 以上一律阻断"挂上去，CI 从第一天就是红的，
然后所有人开始习惯性忽略红色 —— 门禁死了，比没有更糟。

所以这里用的是**基线棘轮**：

- `rules/dep-baseline.json` 记下当前所有存量漏洞，每条含包名、版本、等级、修复性质
- 每次扫描只拦"基线里没有的"新增项
- 修掉一条，就从基线里删一条，基线只降不升

这样门禁从接入第一天就是绿的，而且能持续给出"这次改动引入了新漏洞"的信号 ——
这是真实项目里能让门禁活下来的唯一做法。

新增基线（升级依赖后需要重新登记）：

```bash
python 05-质量门禁/scan_deps.py --insecure --write-baseline 05-质量门禁/rules/dep-baseline.json
```

## 升级性质分级：为什么不能直接说"升到 3.3.11"

扫描器会把每个漏洞的修复版本按"修起来多贵"分四档：

| 分级 | 含义 | 处置 |
|---|---|---|
| 补丁升级 | 同 minor，改版本号就行 | 可以直接修 |
| 次版本升级 | 同 major 升 minor，通常兼容 | 回归一轮再上 |
| 跨大版本·破坏性 | 跨 major，有破坏性变更 | 走技术改造评审 |
| 无修复版本 | 上游没出修复 | 只能规避或等 |

这条分级不是学术分类。拿本次结果举例：`spring-boot:2.6.13` 有 2 个 HIGH，
OSV 说"含修复的最早版本是 3.3.11" —— 但它不会告诉你从 2.6 到 3.x 是
**javax → jakarta 全量迁移**，等于把整个系统重写一遍。

报告直接写"建议升级到 3.3.11"，等于给出一条执行不了的结论。分级之后，
评审会上看到的是"这个排下个迭代、那个直接改版本号"，才谈得下去。

## 硬编码凭证：为什么自己写而不是上 gitleaks

gitleaks / trufflehog 都是成熟工具，但在这个项目上有两个具体问题：

1. **要抓的历史形态很特定** —— 这个项目曾经 15 个测试脚本硬编码库口令，
   写法有三种（`password="xxx"`、`DB_PASSWORD = "xxx"`、`mysql -p口令`），
   通用规则抓不全第三种。
2. **要能零依赖跑** —— 装 Go 二进制在受限环境里是个额外门槛。

`scan_secrets.py` 12 条规则，其中 `MYSQL-CLI-PWD` 专门咬「mysql 命令行里直接跟明文口令」这个写法。
注意它必须区分 `-p` 后面跟什么：

- `-p` 后面是空格 → mysql 交互式提示输入，**合法**
- `-p` 后面是变量引用或引号包起来的变量 → 走环境变量，**合法**
- `-p` 后面是反引号 → 文档里的行内代码引用，**合法**（写文档必然会写到）
- `-p` 后面紧贴一段明文 → 真·明文，**命中**

这条规则一开始写成"`-p` 后面跟什么都算"，结果把文档里所有「`-p` 后面接库名」的写法
全报成高危 —— 9 处误报。误报比漏报更伤门禁的可信度，所以宁可把条件写复杂一点。

另外三条硬性约定：

- **命中内容一律掩码输出**。报告会进仓库、会被截图、会被发到群里，不能二次泄露。
- **白名单必须写原因**。`rules/allowlist.txt` 第三列空着的不收 —— 没有原因的白名单
  等于把门禁关掉，谁都能加。
- **三种扫描模式分开**。`--staged` 给 pre-commit，`--worktree` 给日常，
  `--history` 给发版前。历史扫描慢且会挖出一堆陈年旧账，不该挡在每次提交的路径上。

## 当前结论（2026-12-01 首次接入）

**依赖漏洞**：55 个依赖，114 个漏洞，17 个依赖受影响。

| 维度 | 分布 |
|---|---|
| 严重度 | CRITICAL 11 / HIGH 47 / LOW 13 / 未标注 43 |
| 修复代价 | 补丁 57 / 次版本 29 / 跨大版本 27 / 无解 1 |
| 依赖个数（按首要修复方式） | 补丁 6 / 次版本 6 / 跨大版本 4 / 无解 1 |

可直接修的 12 个依赖：logback、snakeyaml、jackson、mysql-connector-j、
tomcat-embed、spring-webmvc、spring-security-crypto 等，都是同 major 内的版本升级。

需要评审的 4 个：`spring-boot`、`spring-web`、`spring-context`、`spring-expression`
的修复版本都落在 6.x —— 对应 Spring Boot 2.6 已 EOL，安全修复只在 3.x 提供。

**硬编码凭证**：工作区 0 处；git 历史 24 处。

## 第二轮（2026-12-01 晚）：依赖治理 + 口令收敛

### 依赖漏洞：114 → 42

做法是先把能同 major 修的修掉，再给修不了的一条条写清理由，不是"全部升到最新"。

| 组件 | 升级前 | 升级后 | 说明 |
|---|---|---|---|
| Spring Boot | 2.6.13 | **2.7.18** | 2.6 已 EOL；2.7 是最后支持 Java 8 的线，不用改代码 |
| tomcat-embed-* | 9.0.68 | **9.0.121** | 44 条 CVE，同 major 补丁就能全修 |
| jackson-* | 2.13.4 | **2.18.11** | 14 条，仍是 2.x，API 兼容 |
| logback-* | 1.2.11 | **1.2.13** | 1.2 线最后一版 |
| snakeyaml | 1.29 | **1.33** | 1.x 最后一版 |
| log4j-api / to-slf4j | 2.17.2 | **2.25.5** | 桥接件，两个必须同版本 |
| mysql-connector-j | 8.0.31 | **8.2.0** | |
| protobuf-java | — | **3.25.5** | mysql 8.2.0 新带进来的传递依赖 |

**一个必须记住的坑**：`<properties>` 里写 `tomcat.version` 这种覆盖,**只在继承
`spring-boot-starter-parent` 时生效**。本项目为了自定义 compiler/surefire/jacoco 没有继承 parent,
import 进来的 BOM 只读它自己的 properties —— 属性写了等于没写，`mvn dependency:tree` 一看版本纹丝不动。
正确做法是落到 `dependencyManagement` 的显式声明里,**且排在 BOM import 之前**（Maven 取第一条匹配）。

剩 42 条的去向：

| 类别 | 条数 | 处置 |
|---|---|---|
| spring-web / webmvc / context / core / expression / boot | 34 | 只有升 Spring Boot 3.x（Java 17 + jakarta）才有修复版本，登记接受风险 |
| logback-core | 6 | 修复版本在 1.3.x，该线要 slf4j 2.0，与 Boot 2.7 的 1.7 不兼容 |
| spring-security-crypto | 1 | OSV 说的 5.7.16 从未发布，5.7 线已 EOL，无解 |
| snakeyaml | 1 | 2.0 移除了 Boot 2.7 在用的 API，硬升启动失败 |

这 42 条全部写进 `dep-baseline.json`，每条带 `reason` —— 说清是"上游没出修复"还是"升级代价暂时不划算"。
基线不能只是一串 ID，半年后没人分得清"没法修"和"忘了修"。

### 硬编码凭证：从整目录开口改成逐文件

第一版白名单写的是 `01-接口自动化/**` 和 `02-UI自动化/**` —— 这两个目录里**新增任何明文口令都自动豁免**。
门禁等于半关着。现在改成逐文件登记，每个文件写清楚"这些口令只能登录运行时自建的临时账号"。

同时补了一条规则 `PWD-BARE` 和修了一条 `PWD-LITERAL`：

- **`PWD-LITERAL` 漏 JSON 写法**。旧正则 `password\s*[=:]` 遇到 `"password": "xxx"` 会失配 ——
  因为 `password` 后面紧跟的是收尾引号 `"` 而不是 `=`/`:`。加一个 `["']?` 就修好了。
  这条漏报是真漏：只要口令写成 JSON 配置,扫描器一直看不见。
- **新增 `PWD-BARE`（MEDIUM）**。YAML / .properties 里 `password: xxx` 值不带引号,旧规则也不认。
  新规则限定"值以字母开头、6~40 位、整行只有这一项",避免把 `password: ${DB_PASSWORD}` 报进来。

四条规则用样本验过（`{"password":"..."}` / `password: xxx` / `mysql -p口令` / `${DB_PASSWORD}` 不报）。

### 演示账号口令：收敛到种子数据

原来 `123456` 散在 103 处（01/02 层脚本 + 配置 + 文档）。现在：

- 值统一成 `admin123`，BCrypt 哈希写在 `db/03-基线数据/seed_baseline.sql`，文件头列明账号清单
  并标注「仅演示环境使用，禁止用于生产/客户环境」
- 代码侧只留两处默认值：`01-接口自动化/config/config.py` 的 `DEMO_PASSWORD`、
  `02-UI自动化/config.py` 的 `LOGIN_PASSWORD`，都能用环境变量覆盖
- 其余 100+ 处改成引用常量（`page.login(*DEMO_LOGIN)` / `"password": DEMO_PASSWORD`）

注意：**口令写进种子数据不等于安全**。它的价值是让这条口令变成"有主的、环境限定明确的公开约定",
而不是消灭告警。真正让它失效的动作是换掉数据库口令、确认这个口令在任何真实环境都不存在。

### 数据表里的口令：改成占位符

代码里的硬编码清完之后，还有一处扫描器看不见的地方 —— **xlsx 是二进制**，
`scan_secrets.py` 按文本匹配，读不到里面的明文。实际结果：`data/测试数据.xlsx`
里 `TC-AUTH-001` 的请求体写死了 `"password":"<旧口令>"`，数据库口令一换，这条用例
就成了 157 条里唯一的红灯（401）。

现在改成占位符，运行时替换：

- 数据表：`"password":"__DEMO_PASSWORD__"`，由 `01-接口自动化/analyse_case.py`
  的 `_inject_demo_password()` 在组装请求时替换成 `config.DEMO_PASSWORD`
- 用例库（文档性文字）：`"password":"<演示口令>"`，只是说明，不参与执行
- **造数夹具保留明文**：注册/新增用户用的 `Abc12345@` 这类是"给新账号设的口令"，
  不是已有账号的凭证，改成占位符反而会让用例语义变掉
- 顺带修了一个日志泄露：`analyse_case.py` 打印请求体时对键名含 `password` 的值打码

## 已知问题

**扫描器不读二进制文件。** `scan_secrets.py` 只按文本匹配，xlsx/docx/pdf/jar 里的明文
看不到。这类文件的约束靠规范：数据表里只允许出现 `__DEMO_PASSWORD__` 占位符，
文档里只允许写 `<演示口令>`。真要覆盖二进制，得另配 `strings | grep` 或专业工具。

**历史里的明文口令已清理（2026-12-01 夜）。** 用 `git filter-branch` 重写全部提交后强推，
`git log -p --all | grep -c <旧口令>` 现在是 0。备份留在仓库外的 bundle 里。

但必须说清楚：**清历史 ≠ 口令作废**。GitHub 上的旧对象仍可能通过 SHA 直链访问一段时间，
真正让泄露失效的动作是改掉那个口令本身 —— 数据库 root 口令已经换了，这是本轮唯一有实际安全收益的动作。

**Spring Boot 2.6 → 2.7.18 已升，剩 34 条要 3.x。** 2.7 是 Java 8 的最后一条线，
再往上就是 Java 17 + `javax.*` → `jakarta.*` 全量迁移。已记入技术债，不是测试岗能单方面决定的。

**未标注等级的漏洞只剩 1 条。** 第一轮 43 条 UNKNOWN 里，绝大部分随组件升级一起消失了；
剩下的 1 条（spring-boot-autoconfigure）同样要 3.x 才修。扫描器如实标 UNKNOWN，不猜。

## 在企业里对应什么

| 这里的做法 | 企业里的对应物 |
|---|---|
| `scan_deps.py` + OSV | Snyk / Mend / Nexus IQ / GitHub Dependabot |
| `scan_secrets.py` | gitleaks / trufflehog / GitHub Secret Scanning / 内部扫描平台 |
| `dep-baseline.json` 棘轮 | 安全平台的"存量豁免 + 增量卡口"，也叫 vulnerability debt |
| `allowlist.txt` 写原因 | 例外审批流，每条带责任人和到期日 |
| CI 里的 quality-gate job | 研发流水线的安全卡点（quality gate / security gate） |

差别在于企业版多了资产关联（这个漏洞影响的接口有没有对外）、可达性分析
（这个漏洞的代码路径在不在实际调用链上）和到期自动复审。**判定逻辑是同一套。**
