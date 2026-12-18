# coldchain 压测 PERF 台账（2026-12-17）

> 口径：一条瓶颈一条记录。复测纪律 = 同机、同数据（`seed_perf.sql` → `purchase_order` 10,008 行）、同脚本（`plan/S2_mixed.jmx`）、同参数（`think=0`、`ramp=30`、`duration=300`、前 120s 预热不计）、只改一个变量。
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
| 现象 | CAP 首轮与复现轮 `stat_all` **p99 均 59ms**（p50 4–5 / p95 6ms），复现轮 max 1146ms；FIX 100 档 stat p99 41ms / purchase max 1920ms；FIX2 purchase max 742–780ms、user max 770ms。**0 错误**。 |
| 影响 | <1% 请求长尾，p95 基本不变；不是容量结论，不能混进 TPS 判读。 |
| 已排除 | GC（CAP 轮 FGC 0 次、GCT 0.951s / 1192s = 0.08%）；IO（物理读 Δ0，buffer pool 命中 100%）；锁（`Innodb_row_lock_waits` Δ0）；错误（fail=0）。 |
| 候选根因 | ① 同机 JMeter + 应用 + MySQL 抢 CPU 的调度/排队延迟（最主要）；② `OrderTimeoutScheduler.listAll()` 每 60s 全表加载 10,008 行（digest 15 次 / 0.4s，周期性负载源）；③ JMeter 自身大样本 GC。 |
| 证据 | `out/S2_100.jtl`、`out/S2_100_rep.jtl`、`out/FIX_100.jtl`、`out/FIX2_100.jtl`；`evidence/jstat_cap.txt`、`evidence/mysql_cap.txt`、`evidence/cpu_cap.csv` |
| 未闭环原因 | FIX2 轮 `jstat_fix2.log` 未启动成功（0 字节），缺 GC 对照；根因验证需「100 线程 × think=300 单轮 + jstat(5s) + CPU 同时间窗」的专门一轮，本机 CPU 已长期 80–100%，收益低，**移至明天可选** |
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
