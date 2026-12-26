# coldchain 压测 PERF 台账（2026-12-17）

> 口径：一条瓶颈一条记录。复测纪律 = 同机、同数据（`seed_perf.sql` → `purchase_order` 10,008 行；**10 万行放大档单列**，`seed_perf_100k.sql` → 100,008 行）、同脚本（`plan/S2_mixed.jmx`）、同参数（`think=0`、`ramp=30`、`duration=300`、前 120s 预热不计）、只改一个变量。
> 原始结果在 `out/*.jtl`（本地 ~730MB，不入 git），监控与 digest 原件在 `evidence/`。

| 编号 | 级别 | 状态 | 一句话 |
|---|---|---|---|
| PERF-01 | P2（长尾延迟，非错误） | 复现 · **未闭环**（受本机单机条件限制） | 100 线程档 <1% 请求被拉长到 0.6–1.1s，p99 59ms×2 轮 |
| PERF-02 | P1（容量瓶颈） | 已修复 · 复测通过 | DB CPU 被 4 类扫描 SQL 耗尽；容量 1.08k → 1.38k TPS（+28% / 50 档 +44%） |
| PERF-03 | P1（容量瓶颈，二轮） | 已修复 · 复测通过 | `countQuery` 占 DB 时间 86.8%；容量 1.38k → ~6.0k TPS（×4.4），拐点前移到 50 线程 |

---

## PERF-01 · 100 线程档长尾延迟（p99 59ms → max 1.1s）

| 字段 | 内容 |
|---|---|
| 级别 / 状态 | P2 性能缺陷 · 复现 · **未闭环** |
| 场景 / 档位 | S2 100 线程 × think=300（业务混合 1:3:1），以及 FIX / FIX2 100 线程档 |
| 现象 | CAP 首轮与复现轮 `stat_all` **p99 均 59ms**（p50 4–5 / p95 6ms），复现轮 max 1146ms；FIX 100 档 stat p99 41ms / purchase max 1920ms；FIX2 purchase max 742–780ms、user max 770ms。perf01 专项：≥100ms 144 条、≥500ms 1 条、max 516ms，集中于相隔 5.2s 的两次三接口同时停顿。**均 0 错误**。 |
| 影响 | <1% 请求长尾，p95 基本不变；不是容量结论，不能混进 TPS 判读。 |
| 已排除 | GC（CAP 轮 FGC 0 次、GCT 0.951s / 1192s = 0.08%）；IO（物理读 Δ0，buffer pool 命中 100%）；锁（`Innodb_row_lock_waits` Δ0）；错误（fail=0）。 |
| 候选根因 | ① 同机 JMeter + 应用 + MySQL 抢 CPU 的调度/排队延迟（最主要）；② `OrderTimeoutScheduler.listAll()` 每 60s 全表加载 10,008 行（digest 15 次 / 0.4s，周期性负载源）；③ JMeter 自身大样本 GC。 |
| 证据 | `out/S2_100.jtl`、`out/S2_100_rep.jtl`、`out/FIX_100.jtl`、`out/FIX2_100.jtl`、`out/perf01_100.jtl`、`out/perf01d_100.jtl`；`evidence/jstat_cap.txt`、`evidence/mysql_cap.txt`、`evidence/cpu_cap.csv`、`tail_perf01.csv`、`cpu_perf01.csv`、`jmeter_gcutil_perf01.txt`、`summary_perf01d.txt`、`cpu_perf01d.csv`、`jmeter_gcutil_perf01d.txt`、`safepoint_perf01d.txt` |
| perf01 专项（2026-12-18） | 100 线程 × think=300：稳态 323.6 TPS、fail 0，max 516ms；应用 FGC 2→2 / GCT 0.186%，JMeter FGC 恒 1 / GCT 0.022→0.090s，MySQL 锁等待 0 / 物理读 1，CPU 均值 6.4% / 峰值 45.6%。**本轮排除应用 GC、JMeter GC、MySQL 锁/IO、整机 CPU 饱和**；剩非 GC 安全点、进程级调度与周期任务候选。 |
| perf01d 专项（2026-12-20） | 脚本修好（安全点仅命令行传应用 JVM + `unset JAVA_TOOL_OPTIONS` + JMeter GC 监控）后同参数复跑：稳态 96,084 / **321.1 TPS** / fail 0，全段 max **19ms**，**≥100ms 0 条（未复现）**；应用安全点稳态 285 次 max **4.4ms**（全程最大 61.8ms 在启动段）、FGC 2→2 / GCT 0.158%；JMeter FGC 恒 1 / GCT 0.084s；MySQL 锁 Δ0 / 物理读 Δ22；CPU 均值 3.9% / 峰值 **10.9%**。 | 
| 未闭环原因 | 同参数两轮 TPS 相近（323.6 / 321.1），差异在整机负载（CPU 峰值 45.6% vs 10.9%）→ 仍判 **同机抢争/调度延迟为主候选（未单独证认）**；本轮应用/JMeter GC、应用安全点、MySQL 锁/IO 全部无证据。短轮复现率 6/7，S3 60min 0 次。perf01c 轮因全局 `JAVA_TOOL_OPTIONS` 干扰 `jmeter.bat` 失败（已由脚本修复），证据冻结。 |
| 判定 | 复现成立、不计为错误；归因写「同机 CPU 抢争 + 调度延迟（未单独证认）」，不写「已定位」 |

---

## PERF-02 · 容量瓶颈：DB CPU 被深分页 / 冗余 count / 双调用 count 耗尽

| 字段 | 内容 |
|---|---|
| 级别 / 状态 | P1 性能缺陷 · **已修复 · 复测通过** |
| 场景 / 档位 | S5 容量探测：`plan/S2_mixed.jmx`，think=0，ramp=30s，300s 稳态 + 120s 预热；50 / 100 线程（200 未跑，人工暂停） |
| 现象（修复前） | 50 档 915.3 TPS → 100 档 1080.4 TPS（**+18.0%**），`purchase_page` p95 144→299ms（**+108%**）、`user_list` 90→220ms（+144%）→ 命中拐点判据「TPS 增幅 <10% 或 p95 涨 >50%」→ **临界并发 100 线程，容量 ≈ 1.08k TPS**。`mysqld` CPU 持续 100%；`Threads_connected` 恒 11（Hikari 10 + 采样 1，**池 10/10 打满**）；`Threads_running` max 12；物理读 0、锁等待 0。 |
| 根因（digest，前 4 条 = **98.3%** DB 时间 / 6,455.2s） | ① `pageQuery` 深分页 `LEFT JOIN supplier+warehouse` **15,016 行/次**（494,999 次 / 32.2%）；② `COUNT(*) FROM sys_user` 330,282 次 / 23.6%；③ `COUNT(*) FROM purchase_order` 330,280 次 / 23.0%；④ `countQuery` 带**无条件** `LEFT JOIN supplier` **20,015 行/次**（494,970 次 / 19.5%）。另有 `StatController.statAll()` **双调用缺陷**：`countX() != null ? countX() : 0` 每个 count 调两遍 → 每次 `/stat/all` 8 条 count 而非 4 条。 |
| 归因链 | 全部在 InnoDB buffer pool 内完成（逻辑读 ≈ 44.8 万页/s）→ 瓶颈是 **DB CPU 扫描**，不是 IO、锁、GC、连接池。调大连接池预期无效。 |
| 修复（只改 3 个文件） | ① `PurchaseOrderMapper.xml` · `pageQuery` 改**延迟关联**（子查询只取本页 20 个 id，外层 eq_ref 回表）；② `PurchaseOrderMapper.xml` · `countQuery` 的 `left join supplier` 仅 `keyword` 非空时带；③ `StatController.statAll()` 修双调用 + **5s TTL 缓存**（每 5s 4 条 count）。未加 `(order_status, id)` 索引（本脚本不带 status 筛选，测不出）。 |
| 正确性校验 | SQL 等价性已核：page 1 / page 250 / `status=3` / `keyword` / `status+keyword` 的新旧 id 列表一致；count 10008、status3 2008、keyword 10000。`204/204` 接口回归通过。 |
| 复测（think=0，50 / 100 档） | 50 档 915.3 → **1319.3 TPS（+44.1%）**；100 档 1080.4 → **1382.8 TPS（+28.0%）**；`purchase p95/p99` 144/363 → 131/255（50 档）、299/508 → 279/458（100 档）；`stat_all p95/p99` 211/666 → 1/24、308/549 → 1/41；fail 0。容量 **1.08k → 1.38k TPS（+28%）**，拐点仍在 100 线程。 |
| 证据 | `evidence/digest_cap.png`、`jstat_cap.txt`、`mysql_cap.txt`、`cpu_cap.csv`、`digest_fix.txt`、`jstat_fix.txt`、`mysql_fix.txt`、`cpu_fix.csv`；`out/CAP_50/100.jtl`、`out/FIX_50/100.jtl` |
| 行为变更 / 遗留 | `/stat/all` 最多滞后 5s。修复后 `countQuery` 仍占 86.8%（4,925.9s）→ 转 PERF-03。A4 资源安全在 S2 业务轮未采监控（缺口），容量探测轮 CPU 100% 属预期饱和。 |
| 判定 | **修复有效**；根因与归因链成立 |

---

## PERF-03 · 二轮容量瓶颈：`countQuery` 全表 count（占 DB 时间 86.8%）

| 字段 | 内容 |
|---|---|
| 级别 / 状态 | P1 性能缺陷 · **已修复 · 复测通过** |
| 依据（PERF-02 修复后的 digest） | `COUNT(*) FROM purchase_order po`（countQuery，走 `idx_order_time` 覆盖索引）434,548 次 / 4,925.9s = **86.8%**；延迟关联分页 725.2s = 12.8%；`sys_user ORDER BY create_time` 20.8s = 0.4%。 |
| 场景 / 档位 | 同 PERF-02：think=0 / ramp30 / 300s / 120s 预热，50 / 100 线程 |
| 改动（只 1 个文件） | `PurchaseOrderServiceImpl` 新增 `cachedCountQuery(keyword, status)`：`ConcurrentHashMap<String, long[]>` 按 `(keyword,status)` 缓存 `total`，**TTL 5s**，条目 >256 整体 clear；`pageQuery` 列表仍实时查。 |
| 复测（50 / 100 档对照 FIX） | 50 档 1319.3 → **5830.1 TPS（+341.9%，×4.42）**；100 档 1382.8 → **6085.4 TPS（+340.1%，×4.40）**；`purchase p95/p99` 131/255 → **27/45ms**、279/458 → **67/132ms**；`user p95` 79→25、198→66；`stat_all p95/p99` 1/24 → 2/3、1/41 → 1/3；fail 0。**对原始 CAP：50 档 +537%（×6.37）、100 档 +463%（×5.63）**。 |
| 拐点 / 容量 | **拐点前移到 50 线程**（50→100 TPS 仅 +4.4% <10%，`purchase p95` 27→67ms = +148%）→ 同机容量 **≈ 5.8–6.1k TPS**；三轮累计 1.08k → 1.38k → 6.1k。 |
| 修复后 digest（`evidence/digest_fix2.txt`，合计 4,377.5s） | 延迟关联分页 2,108,298 次 / 4,177.0s = **95.4%**；`user_list` 702,745 次 / 117.8s = 2.7%；`countQuery` **2,777 次 / 80.0s = 1.8%**（原 434,548 次 / 4,925.9s，**-99.4% / -98.4%**）；stat 4 条 count 各 120 次共 2.3s；调度器 `listAll()` 15 次 / 0.4s；登录 150 次（=50+100 线程 Once Only）。 |
| 监控 | CPU n=139 avg 80.6% max 99.7%，≥90% 占 **68%**（94/139）、≥95% 占 26%（上轮 34%/12%）；`Threads_connected` 11×135（池仍满）；`Threads_running` max 12；`Questions` Δ2,815,113 / 759s ≈ **3,709 QPS**；逻辑读 Δ293.5M 页；物理读 Δ0、锁等待 Δ0。**本轮 jstat 缺失**（`evidence/jstat_fix2_MISSING.txt`）。 |
| 代价 / 遗留 | `total/pages` 最多滞后 5s；TTL 到期瞬间并发穿透使 countQuery 调用 2,777 次 > 理论 120 次（占 1.8%，可忽略；要干净可加 single-flight）。剩余 **95.4% 是 offset 分页 ~5,000 索引项/次的固有成本** → 再优化需改分页模型（Keyset/限页深），属接口契约变更，不做。同机 6k TPS 是「JMeter+应用+MySQL 同一台机」的上限，**不外推**。 |
| 证据 | `evidence/digest_fix2.txt`、`cpu_fix2.csv`、`mysql_fix2.txt`；`out/FIX2_50.jtl`、`out/FIX2_100.jtl` |
| 判定 | **修复有效且幅度最大**；残余瓶颈为分页模型本身 |

---

## 附：已排除 / 不适用（写报告时直接引用）

| 项 | 结论 | 依据 |
|---|---|---|
| JVM GC | 排除（非主因） | CAP 轮 FGC 0 次、GCT 0.08%；FIX 轮 FGC 2→3、GCT 1.2s / 0.14%；无内存单调上涨 |
| 磁盘 IO / 物理读 | 排除 | `Innodb_buffer_pool_reads` Δ0，命中 100% |
| 锁竞争 | 排除 | `Innodb_row_lock_waits` Δ0 |
| 网络 | 无证据为瓶颈 | 同机回环，JMeter 吞吐未受网络限制；未单独采样 |
| 连接池大小 | 不是根因（池满为结果） | 池 10/10 打满，但 `Threads_running` ≤12、DB CPU 已 100%；调大池预期无效，未做 |
| 慢 SQL 日志 | 指标无效 | 压测前未开 slow log（`long_query_time` 默认 10s），`Slow_queries` Δ0 不可用 → 用 digest 替代 |
| Redis / MQ / 第三方 | 不适用 | `pom.xml` 仅 web / mybatis / mysql / security-crypto / aop / test / h2，无 Redis/MQ/HTTP 客户端 |
| 前端渲染 / 浏览器 | 范围外 | 接口级压测；无独立压测机 |

---

## 附 · S3 长稳（A3 验收证据，2026-12-18；非缺陷）

| 字段 | 内容 |
|---|---|
| 场景 / 档位 | `plan/S2_mixed.jmx`，50 线程 × think=300 × **60min**（120s 预热 + 3480s 稳态），1:3:1；前置 10min 预演（重启 JVM 后正式） |
| 结果 | 稳态 559,171 请求、**TPS 160.7**、**fail 0**（全段 576,214 = 50 登录 + 业务）；p95 stat 1 / purchase 4 / user 2 ms；前 15min p95 = 后 15min p95 = **4ms（比值 1.00 ≤ 1.2）**；12 桶中 00–10 全部 TPS 160.6–160.9 / p95 4ms / fail 0 |
| 资源 | CPU n=747 avg **2.4%** / max 16.1%；MySQL 732 块：`Threads_connected` 恒 11、`Threads_running` max 7、锁等待 Δ0、物理读 Δ0 |
| JVM（jstat -gc 30s × 128） | OC 152MB 时 OU 19→满 → t≈1200s 触发 **唯一 1 次 Full GC（2→3，停顿 96ms）+ 老年代自动扩至 246MB** → OU 回落 36MB(14.5%) → 之后 40min 自然回升 127MB(51.5%)，末 5–7min 平台；GCT 2.511s / 3810s = **0.066%** |
| 口径 | 「老年代无单调上涨」在 Parallel GC 下按「Full GC 后存活集不抬升 + 无连续 Full GC + 停顿 <5%」判 → **通过**（见报告 §3.1） |
| 缺口 | `jstat -gcutil`（gcutil 5s 日志）未生成，已由 `jstat -gc` 覆盖（`evidence/jstat_soak_MISSING.txt`） |
| PERF-01 关联 | 60min 稳态下 **0 次 ≥500ms**（≥100ms 仅 3 次，max 102ms）→ 长尾未复现；PERF-01 仍限 100 线程/饱和同机工况，未闭环 |
| 证据 | `evidence/S3_soak_summary.txt`、`jstat_soak_gc.txt`、`mysql_soak.txt`、`cpu_soak.csv`；`out/S3PRE_50.jtl`（12MB）、`out/S3_soak.jtl`（70.6MB，本地） |

---

## 附 · 10 万行放大档（数据量敏感性，2026-12-20；非缺陷）

| 字段 | 内容 |
|---|---|
| 目的 / 变量 | 单变量：`purchase_order` 10,008 → **100,008 行**（`seed_perf_100k.sql`，27.6MB）；其余同 FIX2（`S2_mixed.jmx`、think=0、ramp=30、300s、预热 120s、50 / 100 线程）；脚本 `retest.sh --rows 100000` |
| 结果（50 / 100 档） | **6039.8 / 6322.3 TPS**（FIX2 5830.1 / 6085.4，+3.6% / +3.9%，噪声内）；`purchase p95/p99` 25/39、54/106ms（FIX2 27/45、67/132，**-7.4% ~ -19.7%**）；`user p95/p99` 23/36、52/102ms；`stat_all p95` 1ms；**fail 0**；稳态 n=1,086,415 / 1,137,388。100 档 max 585ms（purchase）、540ms（user）各偶发 1 条 >500ms，属 PERF-01 已知形态 |
| DB（digest，合计 4,534.6s） | 延迟关联分页 2,174,676 次 / 1.91ms / **91.8%**（单位成本不变）；`countQuery` 3,424 次 / 44.15ms / 151.2s = **3.3%**（单次 28.8→44.2ms ×1.53，5s 缓存压住调用 ≈5.4 次/s）；`listAll()` 7 次 / 447.5ms / 3.1s = 0.07%（单次 ×19，**唯一随行数超线性项**，频次低暂不构成瓶颈）；背景写入 `OrderTimeoutScheduler` 关单 18,888 单（UPDATE 4.8s + COMMIT 90.8s），因 seed 旧单，与 50 档预热 + 稳态前 137s 重叠，100 档无 |
| 资源 | jstat `-gc`：OC 152→409MB、OU max 261MB、FGC 2→4、**GCT 0.328%**（<5%）；O% max 83.8%；JMeter FGC 1→1、GCT 0.849s；MySQL：连接恒 11（池 10+1）、running max 12、锁 Δ0、**物理读 Δ0**（逻辑读 311.2M）→ 全程 buffer pool 命中。**整机 CPU 本轮未采** |
| 判定 | **10 倍行数无容量/延迟恶化**：在全表可装入 buffer pool（27.6MB < 128MB）范围内成立；不覆盖深翻页（page 1–500 仅前 10,000 行）与超 buffer pool 边界 |
| 证据 | `out/summary_scale10x.txt`、`evidence/digest_scale10x.txt`、`out/seed_scale10x.txt`、`out/jstat_scale10x.log`、`out/jstat_gc_scale10x.log`、`out/jmeter_gcutil_scale10x.log`、`out/mysql_scale10x.log`、`out/service_scale10x.log`；`out/scale10x_{50,100}.jtl`（本地） |

---

## 附 · 深翻页档（10 万行 + page 1–5000，2026-12-20；设计限制，非缺陷）

| 字段 | 内容 |
|---|---|
| 目的 / 变量 | 在 10 万行上把 `page` 上限 500 → **5000**（`--rows 100000 --max-page 5000`；平均 offset ≈5 万行、最深 ≈99,980）；其余同 scale10x（S2_mixed、think=0、ramp=30、300s、预热 120s、50 / 100 线程）。**最坏深翻页口径**，业务基线仍看 page 1–500 |
| 结果（50 / 100 档） | **1121.3 / 1116.6 TPS**（对比 1–500 档 6039.8 / 6322.3，**-81.4% / -82.3%**）；`purchase p95/p99` 103/145、216/311ms（1–500 档 25/39、54/106）；`user p95/p99` 88/128、201/289ms；`stat p99` 53/186ms；**fail 0**；稳态 n=201,753 / 200,984。50→100 TPS -0.4%、purchase p95 +110% → **拐点前移 50 线程，深翻页容量 ≈1.1k TPS**。100 档 ≥500ms：purchase 85 条、user 14 条；max 793ms |
| DB（digest 增量，6 条合计 5,791.8s；原表与 scale10x 累计） | 延迟关联分页 **398,433 次 / 14.25ms / 5,676.6s = 98.0%**（1–500 档 1.91ms → **×7.5**，随 offset 近线性）；`countQuery` 2,015 次 / 17.97ms / 36.2s = 0.63%；`user_list` 0.17ms 不变（延迟升高为连接池/DB CPU 排队级联）；调度器关单 14,520 单（COMMIT 47.9s）+ seed INSERT 5.5s |
| 资源 | jstat -gc 21 行 / 600s：OC 143→307MB、OU max 106MB、FGC 2→3、**GCT 0.191%**；O% max 74.9%；MySQL：连接恒 11、running max 12、锁 Δ0、**物理读 Δ0**（仍全在 buffer pool）、逻辑读 Δ458.5M → 无 GC/IO/锁证据，瓶颈=单条分页 SQL 的 offset 扫描 |
| 判定 / 建议 | 深翻页把同机容量从 ≈6.1k 压到 ≈1.1k TPS（-82%），50→100 不再扩展 → 与 PERF-03 残余项一致（offset 分页固有成本），**设计限制、非代码 bug**；产品侧限最大翻页深度或改 Keyset。未改代码 |
| 证据 | `out/summary_deep10x.txt`、`evidence/digest_deep10x.txt`（累计，增量=deep10x−scale10x）、`out/seed_deep10x.txt`、`out/jstat_deep10x.log`、`out/jstat_gc_deep10x.log`、`out/jmeter_gcutil_deep10x.log`、`out/mysql_deep10x.log`、`out/service_deep10x.log`；`out/deep10x_{50,100}.jtl`（本地） |

---

## 附 · S6-confirm 确认/自动派车（2026-12-20；v2.4；基线场景，不参与容量）

| 字段 | 内容 |
|---|---|
| 目的 / 变量 | 补 S6 排除的「确认 0→1 → 自动派车」。造数 `seed_perf_confirm.sql`：5,000 张 `S6C-%` 待确认且已支付（status=0 / payment_status=1）各带 1 条明细（goods_id=1，4.0℃，10 件）；JMX `plan/S6_confirm.jmx`：GET `/purchase/page?keyword=S6C-…` 取 id → PUT `/purchase/update {"orderStatus":1}`；全局递增序号每轮消耗 1 张。依赖：启用路线 17、闲置车辆 10、在岗司机 10（中国籍 5）；confirm 不改车辆/司机状态 |
| 运行 | 试跑 5 线程 × 30s × think300（210 确认 0 撞）；对照 1 线程 × 60s × think300（`out/s6c_t1.jtl`）；基线 5 线程 × 60s × think300 ramp10（`out/S6_confirm.jtl`） |
| 结果（1 线程） | 181 样本 Err 0/3.0/s；confirm_find_id 90 p95 16ms；po_confirm 90 **p95 23ms** p99 26 max 35 avg 20.6ms；DB status=1 90 / task 90 / decl 90 |
| 结果（5 线程） | 858 样本 Err **2 (0.23%)** / 14.3 req/s（≈7.1 次确认/s）；confirm_find_id 428 全成 p95 20ms；po_confirm 425 = 423 成 + **2 fail**（p95 41ms、p99 92ms、max 186ms、avg 21.9ms） |
| 失败根因 | 2 条均业务 code=409：`Duplicate entry 'CD20261220163224098' / 'CD20261220163230452' for key 'customs_declaration.uq_declaration_no'`。`declaration_no = CD + 秒级 yyyyMMddHHmmss + nextInt(1000)`，同秒并发不同订单撞号；`DataIntegrityViolationException` → 409 通用文案、确认事务整体回滚。同类风险 `task_no = T + 毫秒 + nextInt(100)`。**并发缺陷（非性能退化）** |
| DB 核对 | 5 线程后 S6C status=1 423 / status=0 4577、task 423、declaration 423；status=1 且 payment_status≠1 = 0 → 失败整单回滚、无孤儿/半成品 |
| SQL 摘要（清表后） | `digest_s6confirm.txt`：insert task 0.49ms / update order 0.24ms / insert declaration 0.19ms（各 425 次）；大头 countQuery 3.5s、COMMIT 2.0s、**sys_audit_log insert 1.8s（425×4.21ms）**、分页查询 1.5s、明细查询 1.5s |
| 判定 / 下一步 | **确认/派车链路可压、单线程基线可用**；5 线程暴露**并发撞报关单号缺陷 2/425（0.47%）待修**（建议 declaration_no 毫秒+3~4 位随机 / 冲突重试 / DB 序列；409 文案可重试提示；补并发 confirm 用例）。本次未改代码 |
| 遗留 / 收尾 | `retest.sh` 跑前已加 `TRUNCATE events_statements_summary_by_digest`（v2.4，解决 deep10x 累计）；两 seed 清理段已加 `S6C-%`；跑完已恢复 10,008 行、S6C 清零 |
| 证据 | `evidence/S6_confirm_summary.txt`、`evidence/digest_s6confirm.txt`、`evidence/s6confirm_dup_errors.txt`；`out/S6_confirm.jtl`、`out/s6c_t1.jtl`、`out/s6c_probe.jtl`（本地）、`out/service_s6confirm.log` |

### 附 · S6-confirm 修复后复跑（BUG-161 · 2026-12-20 16:41，5 线程 × 60s）

| 字段 | 内容 |
|---|---|
| 修复 | `AutoDispatchServiceImpl.nextNo(prefix)` = 前缀 + 毫秒 `yyyyMMddHHmmssSSS` + 4 位 `AtomicInteger` 序列；`task_no`/`declaration_no` 统一改走它（替换秒级+随机 / 毫秒+2 位随机）；新增白盒 `OrderNoGeneratorTest`（2 例：格式 + 8×100 并发唯一）通过 |
| 复跑 | 重新打包 jar → `seed_perf_confirm.sql`（5,000 张，总 15,008 行）→ 清 digest → `S6_confirm.jmx` 5 线程 × 60s × think300 ramp10（`out/S6_confirm_fix.jtl`） |
| 结果 | **842 样本 Err 0**；`confirm_find_id` 419 p50 13/p95 20/p99 23ms；`po_confirm` 418 **p50 24 / p95 33 / p99 45 / max 156ms**，avg 25.2；14.0 req/s ≈ 7.0 确认/s（与修前 7.1 持平） |
| DB / 日志 | S6C status=1 **418** = task 418 = declaration 418；`payment_status≠1` 0；服务日志 Duplicate/Exception/ERROR = 0 → 修复前 2/425（0.47%）撞号消失 |
| SQL 摘要 | `digest_s6confirm_fix.txt`：写入轻（insert task 0.27ms、update order 0.22ms）；大头 countQuery 418×7.81ms=3.3s、COMMIT 2306×3.45ms=8.0s、sys_audit_log 418×4.5ms=1.9s、明细查 836×1.69ms=1.4s、分页查 id 419×3.16ms=1.3s |
| 判定 | **BUG-161 已修复并复跑验收：0 错**；确认/派车链路 5 线程基线可交付；不参与容量结论 |
| 证据 | `evidence/S6_confirm_fix_summary.txt`、`evidence/digest_s6confirm_fix.txt`；`out/S6_confirm_fix.jtl`、`out/service_s6confirm2.log`（本地） |

### 附 · BUG-161 配套收尾（409 文案 + 接口层并发回归，2026-12-20）

| 字段 | 内容 |
|---|---|
| 409 文案 | `GlobalExceptionHandler.handleDataIntegrityViolation`：`Duplicate entry` → 「数据已存在或正在被并发处理，本次操作未生效，请稍后重试」；外键等保留原文案。白盒 `GlobalExceptionHandlerTest` 2 例 + `OrderNoGeneratorTest` 2 例 → 4/4 通过；Excel 204 条只断言 code=409 不受影响 |
| 接口回归脚本 | `01-api-automation/testcases/test_confirm_concurrent.py`（脚本模式；资源自检不满足则 [SKIP]；按 `CNF<时间戳>*` 清理）；挂 `run.py --suite confirm`（`--all` 同步） |
| 实跑（80 并发 × 2 轮，新 jar 8086 + transport_perf） | 第 1 轮 80/80、task 80、decl 80、单号去重 80/80、0.60s（133 次/s）；第 2 轮 80/80、0.28s（284 次/s）；总计 160 单全部 code=200、落库一致、rc=0；清理 4 表各 160，DB 回到 10,008 |
| 复现力 | 旧实现 k 个同秒并发撞号概率 ≈ 1-exp(-k(k-1)/2000)，k=80 约 96%/轮、2 轮 ≈99.8% |
| 判定 | BUG-161 的两项可选遗留（409 可重试文案、接口层并发确认回归）均已补齐，不改 204 条 Excel 口径 |

### 附 · CI 回归修复（TC-STAT-004 缓存写失效 + Central 429 镜像，2026-12-20）

| 字段 | 内容 |
|---|---|
| 触发 | 用户反馈「CI 集成第二步就出错」→ 拉 GitHub Actions 日志查实：run 62 `[2/7] mvn test` 撞 `repo.maven.apache.org` **429**（重试 3 次全 429）；往前 run 54~61（`d457ec4` 起）稳定红在 `[6/7] 接口自动化` 的 **TC-STAT-004**（`taskCount=14` vs DB 17，203/204） |
| 根因 | ① PERF-02/03 两处 5s 缓存写后不失效 → 建/删任务后 `/stat/all` 读旧快照，与 DB 交叉比对差 3；② CI 共享 runner 出口 IP 被 Maven Central 限流 429 |
| 修复 | ① 新增 `common/CountCacheEvictInterceptor`（MyBatis `Executor.update` 插件）：5 个 mapper 写成功后清 `StatController.clearStatAllCache()` + `PurchaseOrderServiceImpl.clearCountCache()`，缓存字段改 static；白盒 `CountCacheEvictInterceptorTest` 2 例；② `ci.yml` 三个 job 加 Maven 镜像步骤（Google Central 镜像，仅 CI） |
| 验证 | `mvn -o test` **89（88 过/1 跳/0 失败）**；本地 `ci/pipeline.sh --fresh --skip-ui` **7 步全过、接口 204/204**（修复前 203/204）；8085 已停；云端 429 待下次推送验证 |
| 证据 | `evidence/ci_rerun_20261220.txt`；`results.md §24`；缺陷台账 BUG-162 |
| 判定 | 性能缓存回归已闭环；CI 429 属外部限流，镜像兜底已落配置 |

### 附 · 方案A 分页深度上限落地与复测（2026-12-20，v2.8）

| 字段 | 内容 |
|---|---|
| 动因 | §3.4 深翻页档（10 万行 page 1–5000）TPS 1121.3 / 1116.6（-82%）、purchase p95 103 / 216ms；DB 98% 在 offset 分页 SQL（O(offset) 设计限制，非缺陷）。方案A 从「建议」转为实施：把容量挡回 5–6k 档、深翻页不可达 |
| 实现 | `PurchaseOrderServiceImpl.page`：归一化（page≥1、size 1~200）后 `(long)p*s > MAX_OFFSET(10000)` → `IllegalArgumentException`（GlobalExceptionHandler → 400 + 「最多可翻至第 N 页…请筛选」，校验在查库前）；返回体加 `maxPage=10000/s`（size=20→500、200→50） |
| 前端 | `purchase.html`：下一页在 `page≥maxPage` 禁用；`pages>maxPage` 页脚提示「仅支持翻至第 N 页（前 N×size 条）」；业务拒绝 toast 显示后端 `msg`；`goPage` 双重守卫 |
| 用例 | 白盒 `PageDepthLimitTest` 4 例（500/20 允许；501/20 拒绝且 verifyNoInteractions；size=200 时 50/51；归一化优先 + `Integer.MAX_VALUE` 溢出防护）；契约脚本 `verify_rq04_06_api.py` A2/A8/A13~A15；UI `test_21` I3 改 pages+1 并加 501/20 400 断言；`retest.sh --max-page>500` 打 WARN |
| 功能验证 | `mvn -o test` **95（94 过/1 跳/0 失败）**；本地 `ci/pipeline.sh --fresh --skip-ui` **7 步全过、接口 204/204** |
| 复测（干净，`pagecap2`） | 10 万行 page 1–500：**50 线程 5100.9 TPS / p95 33ms**，**100 线程 5072.4 TPS / p95 94ms**，fail 0；GC 0.510%、物理读 Δ0、锁 Δ0；较 scale10x 6039.8 / 6322.3 低 15.5% / 19.8%（同轮 diag1 1 万行 50 档仅 3865 TPS，宿主机状态差异；有效请求路径仅多一次整数比较）→ 维持 5k 档、未回落到 1.1k 档 |
| 首轮污染（作废） | `pagecap`：50 / 100 档 433.3 / 2507.9 TPS。种子 status=0 行 90 天前 → 调度器取消 **18,888 单**；BUG-162 写失效拦截器反复清 count 缓存 → `COUNT(*)` 24,229 次 / 95.13ms / 2,304.9s；修复：两个 seed 的 status=0 行写 `payment_status=1`（不触发超时关单），pagecap2 日志 0 次自动关单 |
| 证据 | `evidence/digest_pagecap2.txt`、`out/summary_pagecap2.txt`、`out/retest_pagecap2_console.log`、`out/service_pagecap2.log`、`out/jstat_pagecap2.log`、`out/mysql_pagecap2.log`；首轮 `evidence/digest_pagecap.txt`；`results.md §25`；报告 v2.8 §3.6 |
| 判定 | 方案A 已实施并复测：深翻页（page>500 或 page×size>10000）400 拒绝且不查库；合法档 page 1–500 保持 5k 档、0 错；Keyset（方案B）仅保留提案 |
