# coldchain 压测结果与证据（2026-12-17）

> 环境：单机 Windows（同一台机器压与被压）；被测 `coldchain-0.0.1-SNAPSHOT.jar`（端口 8086，库 `transport_perf`，`logging.level.com.example.coldchain.mapper=info`）+ MySQL 8.0.23；JMeter 5.6.3；JDK 1.8.0_261。
> 数据：`purchase_order` 10,008 行（8 种子 + 10,000 造数，见 `seed_perf.sql`）；`sys_user` 17、`supplier` 12、`warehouse` 17；共 27 表。
> 脚本：`plan/S1_baseline.jmx`、`plan/S2_mixed.jmx`（混合 1:3:1 = Throughput Controller 20/60/20，think 300ms）；门槛跑前写死：`thresholds.md`。
> 口径：所有数字只对「同机、本数据集、本实例」成立；单机绝对 TPS 不外推到生产，只用于相对比较与拐点判定。

## 1. S1 基准（`/stat/all`，1 线程 × 100 次）

| 请求 | 成功 / 失败 | p50 | p95 | p99 | avg | max |
|---|---|---|---|---|---|---|
| 100 | 100 / 0 | 7ms | **8ms** | 9ms | 6.7ms | 9ms |

门槛推导：`max(基线 p95 × 5, 500ms) = max(40, 500) = 500ms`（500ms 兜底生效）。

## 2. S2 混合阶梯（think=300ms，每档 420s = 120s 预热 + 300s 稳态）

| 线程 | 稳态请求 | TPS | 每线程 TPS | stat_all p95/p99 | purchase p95/p99 | user p95/p99 | fail |
|---|---|---|---|---|---|---|---|
| 1 | 974 | 3.3 | 3.30 | 8 / 8 | 11 / 11 | 3 / 3 | 0 |
| 5 | 4890 | 16.4 | 3.28 | 6 / 9 | 10 / 11 | 2 / 2 | 0 |
| 10 | 9790 | 32.7 | 3.27 | 6 / 6 | 10 / 11 | 1 / 2 | 0 |
| 20 | 19565 | 65.4 | 3.27 | 6 / 7 | 10 / 11 | 1 / 2 | 0 |
| 50 | 48940 | 163.5 | 3.27 | 6 / 9 | 10 / 12 | 1 / 2 | 0 |
| 100 | 97537 | 325.9 | 3.26 | 6 / **59** | 11 / **15** | 1 / 3 | 0 |

- 混合比例生效：100 档 `19508 : 58522 : 19507 = 20.0 : 60.0 : 20.0`。
- **A1 通过**：10 线程档 32.7 TPS（业务峰值 5 QPS 的 6.5 倍），p95 ≤ 10ms（门槛 500ms），fail=0。
- **A2 通过**：50 线程档 163.5 TPS，p95 ≤ 11ms（门槛 1s），fail=0。
- **未触拐点**：每线程 TPS 恒定 ~3.27（think 300ms 的理论上限 3.33），1→100 线程严格线性。
- 观察项：100 档 `stat_all` p99 59ms（p95 仍 6ms）。

## 3. PERF-01 长尾复现（100 线程 think=300 重跑）

| 项 | 首轮 | 复现轮 |
|---|---|---|
| 稳态样本 | 19508 | 19425 |
| fail | 0 | 0 |
| p50 / p95 | 5 / 6 ms | 4 / 6 ms |
| **p99** | **59ms** | **59ms** |
| max | — | 1146ms |

两轮 p99 相同 → **复现**，记 **PERF-01**（长尾延迟，<1% 请求被拉长到 59ms~1.1s；非错误）。

## 4. 容量探测（同脚本 `-Jthink=0`，50 / 100 线程；200 未跑）

| 线程 | 稳态样本 | TPS | 增幅 | stat_all p95/p99 | purchase p95/p99 | user p95/p99 | fail |
|---|---|---|---|---|---|---|---|
| 50 | 164675 | 915.3 | — | 211 / 666 | 144 / 363 | 90 / 237 | 0 |
| 100 | 91397 | **1080.4** | **+18.0%** | 308 / 549 | 299 / 508 | 220 / 397 | 0 |
| 200 | — | — | — | — | — | — | 未跑（mysqld CPU 100% 持续，人工暂停；拐点判据已满足） |

**拐点判定**：50→100 档 TPS 仅 +18.0%，`purchase p95` 144→299ms（**+108%**）、`user p95` 90→220ms（+144%）、`stat p95` 211→308ms（+46%）→ 命中「加档 TPS 增幅 <10% 或 p95 同比涨 >50%」→ **临界并发 = 100 线程；容量 ≈ 1.0–1.1k TPS（同机条件）**。

## 5. 监控证据（`evidence/` 原件）

### 5.1 CPU（`cpu_cap.csv`，`\Processor(_Total)\% Processor Time`，5s × 115 样本，21:11–21:21）

- 均值 **76.8%**，峰值 **99.85%**；≥90% 占 35%（40/115），≥80% 占 72%（83/115）
- 压测停止后回落 1.7%–5.7% → 负载驱动，非后台常驻
- 进程级：mysqld 持续 100%（现场进程观察，未落盘成文件）

### 5.2 JVM（`evidence/jstat_cap.txt`，1s × 1192 行，21:11–21:31）

| 指标 | 读数 |
|---|---|
| FGC / FGCT | 3 → 3 / 0.220s → 0.220s（**窗口内 0 次 Full GC**） |
| YGC / YGCT | 147 → 253 / 0.406s → 0.731s（单次 ~3.1ms） |
| GC 总停顿 GCT | 0.951s / 1192s = **0.08%** |
| 老年代 O | 30.1% → 35.0%（压测期间缓升后平台）→ 40.3%（停压后第 253 次 YGC 时） |
| 元空间 M | 93.56% → 93.70% |
| 新生代 E | 峰值 99.75%（正常轮转） |

→ **GC 排除**：GC 总停顿 0.95s、0 次 Full GC，无法解释 p99=59ms 与 1s 级长尾。

### 5.3 MySQL（`evidence/mysql_cap.txt`，5s × 113，21:11:12–21:21:05）

| 指标 | 读数 | 解读 |
|---|---|---|
| `Threads_connected` | 11（113/113 次） | 10 Hikari + 1 采样 → 连接池 100% 饱和 |
| `Threads_running` | max 12（12×80、2×18、11×12、10×2、8×1） | 池内 10 条查询持续在 DB 执行 |
| `Questions` | 1,149,222 → 2,491,880（Δ1,342,658 / 593s ≈ **2,264 QPS**） | 按 20/60/20 ×（stat 8 条 count + purchase 2 条 + user 1 条 = 3.0 条/请求）→ 预期 ~2,700–3,000 QPS，量级一致（窗口未完整覆盖） |
| `Innodb_buffer_pool_reads` / `read_requests` | Δ0 ／ Δ265,591,453（≈44.8 万次/秒逻辑读） | 物理读 0、命中 100% → 瓶颈是 CPU 扫描不是 IO |
| `Innodb_row_lock_waits` | Δ0 | 无锁竞争 |
| `Slow_queries` | Δ0 | 指标无效（压测前未开 slow log，`long_query_time` 默认 10s） |

## 6. 归因：热 SQL（`performance_schema.events_statements_summary_by_digest`，`evidence/digest_cap.png`）

| # | SQL（截断） | 调用 | avg | 累计耗时 | 占比 | rows_examined | 行/次 |
|---|---|---|---|---|---|---|---|
| 1 | `SELECT po.*, s.supplier_name, w.warehouse_name FROM purchase_order po LEFT JOIN …` | 494,999 | 4.21ms | 2,081.5s | 32.2% | 7,432,738,920 | ~15,016 |
| 2 | `SELECT COUNT(*) FROM sys_user` | 330,282 | 4.61ms | 1,524.2s | 23.6% | 0* | — |
| 3 | `SELECT COUNT(*) FROM purchase_order` | 330,280 | 4.49ms | 1,482.9s | 23.0% | 0* | — |
| 4 | `SELECT COUNT(*) FROM purchase_order po LEFT JOIN supplier s ON po.supplier_id=s.id` | 494,970 | 2.54ms | 1,257.1s | 19.5% | 9,906,859,152 | ~20,015 |
| 5 | `SELECT COUNT(*) FROM transport_task WHERE deleted=?` | 330,272 | 0.12ms | 39.3s | 0.6% | 6,935,704 | 21 |
| 6 | `SELECT COUNT(*) FROM goods WHERE deleted=?` | 330,262 | 0.11ms | 35.5s | 0.6% | 4,293,430 | 13 |
| 7 | `SELECT * FROM sys_user ORDER BY create_time DESC` | 164,847 | 0.17ms | 27.9s | 0.4% | 5,604,454 | 34 |
| 8 | `COMMIT` | 2,026 | 3.35ms | 6.8s | 0.1% | 0 | — |

`*` 摘要表这两条 count 的 rows_examined 返回 0（字段口径问题），但 avg 4.6/4.5ms 说明有成本。合计 6,455.2s；**前 4 条占 98.3%**。

**PERF-02（性能缺陷·容量瓶颈）**：`/purchase/page` 每次「深分页 select（~15,016 行/次）+ 带无条件 LEFT JOIN 的 count（~20,015 行/次）」，`/stat/all` 每次 4 个实时 `count(*)`（两条大表各 4.5ms）；全部在 InnoDB buffer pool 内完成（物理读 0），**把 DB CPU 耗尽** → 连接池 10/10 打满、拐点 100 线程。

**修复候选（只选 1 条做前后对比）**
1. `pageQuery` 延迟关联（先取 20 个 id 再回表）；
2. `countQuery` 去掉无条件 `LEFT JOIN supplier`（仅 keyword 时需要）+ `purchase_order(order_status, id)` 组合索引；
3. `/stat/all` 4 个 `count(*)` 加短 TTL 缓存或合并；
4. 产品侧限制最大翻页深度（需产品确认）。

## 7. 判定汇总

> 注：此表为 21:30 首轮结论，**已过时**；PERF-02/03 已修复复测，终版判定见 §12 与 `性能测试报告.md`。

| 项 | 结论 |
|---|---|
| A1（10 线程档 5 QPS 目标） | 通过（32.7 TPS，p95 10ms，fail 0） |
| A2（50 并发） | 通过（163.5 TPS，p95 11ms，fail 0） |
| B1 拐点 | 100 线程（think=0 场景），~1.08k TPS |
| PERF-01 长尾 | 复现；排除 GC；指向同机 CPU 竞争与 DB 排队；未闭环 |
| PERF-02 容量瓶颈 | 已归因到 3 类 SQL；未修复未复测 |
| A3 长稳（S3 ≥1h） | 未做 |

## 8. 已知缺口（写报告时如实保留）

1. 未用独立压测机（JMeter 与被测/MySQL 同机），绝对 TPS 不可外推；
2. 未开 slow log，`Slow_queries` 无效，慢 SQL 证据改用 digest；
3. 进程级 CPU 未落盘（仅总 CPU csv + 现场观察）；
4. 200 线程档未跑、修复前后复测未做、S3 长稳未做；
5. `page=1~500` 随机是测试参数假设，可能严于真实翻页深度（与 SQL 缺陷分开写）；
6. `sys_user` 仍为种子 17 行（计划 500 行未造），`/user/list` 只验证了最小值；
7. 已解释：digest 中 4 个 count 各约 330k 次 = `/stat/all` 实际 165k 次 × 2（`StatController.statAll` 的 `countX() != null ? countX() : 0` 每个 count 调了两遍，每次请求 8 条 count 而非 4 条）；`165k : 495k : 165k = 20/60/20`，权重无误。已纳入 PERF-02 修复。

## 9. 文件清单

| 文件 | 说明 |
|---|---|
| `plan/S1_baseline.jmx` | 基准脚本（stat_all 1 线程 × 100） |
| `plan/S2_mixed.jmx` | 混合脚本（1:3:1，think/threads/ramp/duration 命令行传参） |
| `thresholds.md` | 跑前写死的门槛与判据 |
| `seed_perf.sql` | 造数脚本（清残留 + 10,000 行 + 校验） |
| `evidence/digest_cap.png` | digest 前 8 条 + jstat 尾部截图 |
| `evidence/jstat_cap.txt` / `mysql_cap.txt` / `cpu_cap.csv` | 监控原件（`.txt` 为避免被 `*.log` 规则挡在 git 外；`out/` 下有同名 `.log`） |
| `out/*.jtl`、`out/S*_*/`、`out/CAP_50/` | 原始结果与 HTML 报告（131MB，本地保留，不入 git） |

## 10. PERF-02 修复（2026-12-17 21:42，已改代码 · 待复测）

| 文件 | 改动 | 修复前依据 |
|---|---|---|
| `PurchaseOrderMapper.xml` · `pageQuery` | 延迟关联：子查询只取本页 id，外层回表 join 20 行 + supplier/warehouse | 32.2% DB 时间；15,016 行/次 |
| `PurchaseOrderMapper.xml` · `countQuery` | `left join supplier` 仅 `keyword` 非空时带 | 19.5% DB 时间；20,015 行/次 → 约 10,008 行/次 |
| `StatController.statAll` | ① 修 count 双调用（8 条 → 4 条/次）；② 5s TTL 缓存（每 5s 4 条 count） | 23.6% + 23.0% DB 时间 |

- 正确性：SQL 等价性已核对（page 1 / page 250 / keyword 的 id 列表一致；count 10008；keyword 计数 10000），`mvn -o -DskipTests compile` 通过。
- 行为变更：`/stat/all` 最多滞后 5s。
- 未改：`(order_status, id)` 索引（本脚本不带 status 筛选，测不出）；`OrderTimeoutScheduler.scan()` 每 60s `listAll()` 全表加载 10,008 行（新增 PERF-01 候选来源，本轮不动）。
- 预期：行扫描量 20.6B → 7.5B（-64%）；对照基线 50 档 915.3 TPS / 100 档 1080.4 TPS（purchase p95 144 / 299ms）。

### 10.1 修复后实测（22:03–22:08，`out/FIX_50.jtl`、`out/FIX_100.jtl`；同参 think=0 / ramp30 / 300s / 120s 预热）

| 指标 | 50 档：修复前 → 后 | 变化 | 100 档：修复前 → 后 | 变化 |
|---|---|---|---|---|
| TPS | 915.3 → **1319.3** | **+44.1%** | 1080.4 → **1382.8** | **+28.0%** |
| 稳态样本 n | 164,675 → 237,355 | — | 91,397 → 248,756 | — |
| stat_all p95 / p99 | 211 / 666 → **1 / 24** ms | -99.5% / -96.4% | 308 / 549 → **1 / 41** ms | -99.7% / -92.5% |
| purchase p95 / p99 | 144 / 363 → **131 / 255** ms | -9.0% / -29.8% | 299 / 508 → **279 / 458** ms | -6.7% / -9.8% |
| user p95 / p99 | 90 / 237 → **79 / 168** ms | -12.2% / -29.1% | 220 / 397 → **198 / 340** ms | -10.0% / -14.4% |
| fail | 0 → 0 | — | 0 → 0 | — |

- **结论：修复有效**（0 错）。拐点仍在 **100 线程**：FIX 50→100 TPS 仅 +4.8%（<10%），purchase p95 131→279（+113%）；容量 **1.08k → 1.38k TPS（+28%）**。
- 监控（`evidence/cpu_fix.csv`、`jstat_fix.txt`、`mysql_fix.txt`）：CPU 均值 81.7%、峰 100%、≥80% 占 89%；`Threads_connected` 11×130（池 10/10 满）；`Threads_running` max 12；`Questions` Δ1,015,646 / 680s ≈ 1,494 QPS；jstat FGC 2→3、GCT 1.200s（0.14%）、O 13.4→21.3%；物理读 Δ0、锁等待 Δ0。
- 修复后热 SQL（`evidence/digest_fix.txt`，仅复测饱和段）：`COUNT(*) FROM purchase_order`（countQuery）434,548 次 / 4,925.9s / **86.8%**；延迟关联分页 725.2s / 12.8%；user_list 20.8s；stat 缓存后 4 条 count 各 120 次共 2.9s；旧形态全表 join 14 次（`OrderTimeoutScheduler.listAll()`，30,024 行/次）0.2s。
- 新热点：`countQuery` 每次翻页全表 count 10,008 行（`idx_order_time` 覆盖索引）→ 下一轮候选：5s TTL 缓存（keyword+status 维度）或 page==1 才现算 total。
- 待补：204 回归输出确认；PERF-01 长尾未闭环（FIX 100 档 stat p99 41ms、purchase max 1920）。

## 11. PERF-03 二轮：countQuery 5s 缓存（2026-12-17 22:21–22:33 复测）

改动：`PurchaseOrderServiceImpl.cachedCountQuery(keyword, status)` —— 按 (keyword,status) 的 `total` 5s TTL 缓存（ConcurrentHashMap，>256 条清空）；`pageQuery` 仍实时。代价：total/pages 最多滞后 5s。

| 指标 | 50 档 FIX → FIX2 | 变化 | 100 档 FIX → FIX2 | 变化 |
|---|---|---|---|---|
| TPS | 1319.3 → **5830.1** | **+341.9%（×4.42）** | 1382.8 → **6085.4** | **+340.1%（×4.40）** |
| 对原始 CAP | 915.3 → 5830.1 | **+537%** | 1080.4 → 6085.4 | +463% |
| stat_all p95 / p99 | 1 / 24 → **2 / 3** ms | — | 1 / 41 → **1 / 3** ms | — |
| purchase p95 / p99 | 131 / 255 → **27 / 45** ms | -79.4% / -82.4% | 279 / 458 → **67 / 132** ms | -76.0% / -71.2% |
| user p95 / p99 | 79 / 168 → **25 / 41** ms | -68.4% / -75.6% | 198 / 340 → **66 / 132** ms | -66.7% / -61.2% |
| fail | 0 | — | 0 | — |

- 拐点前移到 **50 线程**（50→100 TPS 仅 +4.4%，purchase p95 27→67 即 +148%）→ 容量 **≈5.8–6.1k TPS（同机上限）**；三轮累计 1.08k → 1.38k → 6.1k。
- 修复后热 SQL（`evidence/digest_fix2.txt`，合计 4,377.5s）：延迟关联分页 2,108,298 次 / 4,177.0s = **95.4%**；user_list 117.8s = 2.7%；countQuery **2,777 次 / 80.0s**（原 434,548 次 / 4,925.9s，-99.4% / -98.4%）；stat 4×count 各 120 次共 2.3s；调度器 listAll 15 次 0.4s；登录 150 次（=50+100 线程 Once Only）。
- countQuery 2,777 次 > 理论 120：TTL 到期点并发穿透（无 single-flight）；占比 1.8%，可忽略。
- 监控：CPU n=139 avg 80.6% max 99.7%、**≥90% 68%（94/139）、≥95% 26%**（上轮 34% / 12%）；`Threads_connected` 11×135；`Threads_running` max 12；`Questions` Δ2,815,113 / 759s ≈ 3,709 QPS；逻辑读 Δ293.5M 页（≈38.7 万页/s）、物理读 0、锁等待 0。
- **jstat 本轮缺失**（`out/jstat_fix2.log` 0 字节，`evidence/jstat_fix2_MISSING.txt`）。
- 剩余 95.4% 为分页 ~5,000 索引项/次 的固有成本 → 再优化需改分页模型（Keyset/限页深），属契约变更，暂不做。

## 12. 收尾与终版判定（2026-12-17 22:50）

- **204 接口回归**：FIX、FIX2 两轮均 **204/204 通过**（2026-12-17 22:43 用户确认）→ 两轮改动无功能回退。
- **交付物**：`06-performance/性能测试报告.md`（1 页：结论 / 验收单 A1–A4、B1–B3 / 三轮对比 / 根因修复 / 场景能测不能测 / 遗留风险 / 证据索引）、`06-performance/PERF-台账.md`（PERF-01 未闭环、PERF-02/03 已闭环 + 已排除项表）。
- **终版判定**：A1 ✅（10 线程 32.7 TPS、p95 10ms、fail 0）、A2 ✅（50 线程 163.5 TPS、p95 11ms、fail 0）、A3 ❌ 未跑（移至 2026-12-18）、A4 ⚠️ 部分（业务轮未采资源 / 容量轮 DB CPU 100% 属预期饱和 / GC 0.08–0.14% / 慢日志未开用 digest 替代）、B1 ✅ 拐点 50 线程 ≈5.8–6.1k TPS、B2 ✅、B3 ✅（PERF-01 复现未闭环）→ **No-Go 四条均未触发 → 有保留通过**。
- **本机能力与场景取舍**（本机 Ryzen 5 6600H 6C12T / 15.2GB，JMeter+应用+MySQL 同机）：
  - 能测且已跑：S1 基准、S2/S4 业务混合阶梯、S5 容量探测 50/100（拿到拐点即停）。
  - 能测、移至明天：S3 长稳（50 线程×60min，负载约 160 TPS）、S6 写链路基线（需 seed 重置）、10 万行放大档。
  - **不做**：200 线程档（100 档 CPU 已 100%，同机 JMeter 先到顶）、尖峰突增（同机瞬时拉线程＝压测端污染）、独立压测机/双机/生产同构（仅一台 PC，绝对 TPS 不外推）。
  - 不适用：Redis/MQ/缓存/第三方/前端渲染（无依赖，接口级范围）；慢 SQL 日志本轮未开。
- **代码变更**（3 文件，待提交）：`StatController.java`、`PurchaseOrderServiceImpl.java`、`PurchaseOrderMapper.xml`。
- **明日**：A3 长稳（jstat 5s，先 `wc -l` 确认有行）→ 报告升 v2；可选写链路 / 10 万放大 / PERF-01 专门一轮 / `retest.sh`。

## 13. S3 长稳（A3 验证 · 2026-12-18，50 线程 × think=300 × 60min，含 10min 预演）

**预演（`out/S3PRE_50.jtl`，duration=600）**：稳态 n=76,948、TPS=160.6、**fail=0**；p95 stat 1 / purchase 4 / user 2 ms；CPU n=143 **均值 3.2% 峰值 11.4%**；MySQL `Threads_connected` 11×144、`Threads_running` max 6。
jstat 观察项：O% 14.68→75.77、FGC 2→2、GCT 0.683s。查绝对量：OC=131MB / OU=100MB，JVM 默认初始堆 244MB、最大 3.8GB、Parallel GC、未扩容 → **小堆预热，不判泄漏**。为排除干扰，重启 8086（新 JVM）后跑正式。

**正式（`out/S3_soak.jtl`，70.6MB，576,214 行 = 登录 50 + 业务 559,171；全段 fail 0）**

| 项 | 实测 | A3 判据 | 判定 |
|---|---|---|---|
| 吞吐 / 错误 | 稳态 n=559,171，**TPS 160.7**，**fail 0** | 无新错误类型 | ✅ |
| p95 漂移 | 前 15min **4ms** → 后 15min **4ms**，比值 **1.00** | ≤ 1.2 | ✅ |
| 分桶稳定性 | 00–10 桶 n 48,179–48,256、TPS 160.6–160.9、p95 恒 4ms、fail 0（11 桶为收尾 28,842 / 179s） | 无台阶/上升 | ✅ |
| 连接 | 732 块采样 11:23–12:25：`Threads_connected` **恒 11**、`Threads_running` max 7、锁等待 Δ0、物理读 Δ0 | 不持续增长 | ✅ |
| CPU | 747 样本 avg **2.4%**、max **16.1%**、≥50% 零次 | <80% | ✅ |
| JVM / GC | 128 行 ×30s：OC 152MB（OU 19→满）→ 约 20min **1 次 Full GC（FGC 2→3，停顿 96ms）+ 老年代自动扩 246MB** → OU 回落 **36MB(14.5%)** → 之后 40min 自然回升至 127MB(51.5%)、末 5–7min 平台（停压后 132.5MB）；FGC 全程仅 +1 次；**GCT 2.511s / 3810s = 0.066%** | 无泄漏、GC 停顿 <5% | ✅（见口径说明） |
| 尾部 | 稳态中 ≥100ms **3 次**（stat 1 / purchase 1 / user 1，max 100–102ms）、**≥500ms 0 次** | 观察 | 无长尾异常 |

- **口径说明（重要，写报告要保留）**：A3 原话「老年代无单调上涨」按字面不满足（14.5% → 51.5%）。但 Parallel GC 的 YGC 不回收老年代，两次 Full GC 之间老年代必然被晋升逐步填满，这是正常形态；**「无泄漏」的正确判据 = Full GC 后存活集（OU）不抬升 + 无连续 Full GC + GC 停顿占比 <5%**。本轮 GC 后 OU 低点 36MB、全程仅 1 次 Full GC、停顿 0.066%，按此口径通过。报告已注明该口径调整。
- **缺口**：`out/jstat_soak.log`（gcutil 5s）未生成（原因未查，已标 `evidence/jstat_soak_MISSING.txt`），JVM 数据由 `jstat -gc`（30s）完整覆盖。
- **PERF-01 更新**：60min 稳态（160 TPS）下 ≥500ms 为 0，长尾未复现 → 长尾只在 100 线程 think=300 / 饱和压测工况出现，仍属未闭环（同机抢争+调度候选）。
- **验收**：**A3 通过**；A4 本轮满足（业务级长稳）；整体判定 → **通过（同机条件下）**，保留：A4 历史 S2 轮未采监控、PERF-01 未闭环、绝对 TPS 不外推。
- 证据：`evidence/{S3_soak_summary.txt, jstat_soak_gc.txt, mysql_soak.txt, cpu_soak.csv, jstat_soak_MISSING.txt}`；原始 `out/S3PRE_50.jtl`、`out/S3_soak.jtl`（~83MB，本地）。

## 14. S6 写链路基线（2026-12-18，`plan/S6_write.jmx`，5 线程 × think=300 × 60s）

- 链路：`POST /purchase/add`（orderStatus=0，supplierId=1/warehouseId=1）→ `GET /purchase/page?keyword=<orderNo>`（取刚建单据 id）→ `PUT /purchase/update {"id":..., "remark":"S6 update"}`；一次迭代 3 请求。
- **范围修正**：不含「确认 → 自动派车」——`AutoDispatchServiceImpl` 要求 `payment_status=1`（add 写死 0）+ 明细 + 闲置车辆/路线；新建单走不到，且自动派车消耗资源，不适合做 5 线程基线，按范围排除并在报告注明。
- 实测（`out/S6_write.jtl`，870 样本 = 登录 5 + 业务 865，**Err 0**）：

| 采样器 | n | fail | p50 | p95 | p99 | max | avg |
|---|---|---|---|---|---|---|---|
| po_add | 290 | 0 | 10 | **13** | 15 | 22 | 10.3 |
| po_find_id | 289 | 0 | 14 | **16** | 17 | 20 | 14.3 |
| po_update | 286 | 0 | 10 | **12** | 15 | 17 | 9.9 |
| login | 5 | 0 | 65 | 81 | 81 | 81 | 68.6 |

- 总吞吐 14.5 req/s（≈4.8 迭代/s，5 线程 × think300 下）；290/289/286 的差额是 60s 到点瞬间迭代被中断（正常截断，无错误）。
- DB 核对：落库 `S6-*` 579 行（两轮 60s：12:41 重复触发一轮 + 12:44 归档轮；分别为 289 / 290），`remark='S6 update'` 571 行（285+286），`order_status` 无 NULL，明细/任务关联 0；清理后 **po_rows=10008**、`S6-%` 0 行。`seed_perf.sql` 已加 `DELETE ... 'S6-%'`。
- 判定：**写链路基线可用**（0 错、p95 13/16/12ms、更新实落库）；**不参与容量与拐点结论**。证据：`evidence/S6_write_summary.txt`。

## 15. 复测脚本化（2026-12-18）

- `06-performance/retest.sh`（Git Bash 一条命令）：停旧 8086/jstat →（`--build` 可选）`mvn -o package` → `seed_perf.sql`（校验 10008）→ 起 8086 → 登录/分页冒烟 → 起监控（`jstat -gcutil` 5s、`jstat -gc` 30s、MySQL 5s loop）→ 按 `--threads` 逐档跑 `plan/S2_mixed.jmx` → 停监控 → digest tee `evidence/digest_<tag>.txt` → `summarize.py` 汇总。`--dry-run` 只打印计划；`--keep-service` 保留实例；`--think/--duration/--ramp/--warmup` 传参（长稳 = `--threads 50 --duration 3600 --think 300 --warmup 120`）。
- `06-performance/summarize.py`：通用读数（稳态 TPS/fail/各 label p50-p95-p99-max/avg + jstat -gc 绝对 OU/OC/FGC/GCT + gcutil + MySQL 连接/锁/读/Questions 增量），仅英文输出防控制台乱码。
- **自测**：`retest.sh --tag selftest --threads 1 --duration 15 --think 300 --ramp 1 --keep-service` 端到端通过（45 样本、3.2 TPS、Err 0、监控落盘、digest/summary 生成；产物随后清理）。
- 注意：仍只操作 `transport_perf`（seed 会重灌 10008）；脚本不打包除非 `--build`；requirement：MySQL8 已启动、`D:/tools` 下 JMeter/Maven 路径存在。

## 16. PERF-01 专项第一轮（2026-12-18，tag=perf01，有效数据）

- 参数：`S2_mixed.jmx`，100 线程 × think=300ms × ramp=30s × duration=420s，预热 120s；同机应用 + MySQL + JMeter。
- 结果：稳态 **96,834 请求 / 323.6 TPS / fail 0**；stat_all p50/p95/p99/max = **1/2/3/20ms**，purchase_page = **3/4/6/21ms**，user_list = **1/2/5/20ms**。全段最大 **516ms**。
- 长尾：≥100ms **144 条**，≥500ms **1 条**；集中在 15:20:03（51 条）与 15:20:08（93 条），两峰相隔 5.2s，三个接口同时受影响 → 全局短暂停形态，不是单条慢 SQL。
- 应用 GC：`jstat -gcutil` 87 行，FGC **2→2**、GCT **0.781s / 420s = 0.186%** → 不支持应用 GC 导致。
- JMeter GC：`jstat -gcutil` 86 行，FGC 恒 1、GCT 仅 **0.022→0.090s** → 不支持压测端 GC 导致。
- MySQL：锁等待增量 **0**、物理读增量 **1**；长尾窗口 Questions 无突增 → 不支持锁、IO 或查询尖峰。
- 整机 CPU：109 样本，均值 **6.4%**、峰值 **45.6%** → 本轮不支持整机 CPU 饱和解释。
- 结论：PERF-01 复现，但幅度较历史轮轻；应用/JMeter GC、MySQL 锁与物理读、整机 CPU 饱和均无本轮证据。剩余候选：**单 JVM 非 GC 安全点、操作系统调度/进程级抢占、后台周期任务**。安全点参数尚未采集，**未闭环**。
- 证据：`evidence/tail_perf01.csv`、`cpu_perf01.csv`、`jmeter_gcutil_perf01.txt`、`digest_perf01.txt`；原始 `out/perf01_100.jtl`、`out/jstat_perf01.log`、`out/jstat_gc_perf01.log`、`out/mysql_perf01.log`。

## 17. PERF-01 安全点采集轮（tag=perf01c，基础环境失败，无压测样本）

- 应用：16:04:21 Tomcat 在 8086 启动，登录/分页冒烟通过，说明应用与数据库正常；16:13:16 脚本清理时关闭。
- 应用安全点：成功记录 **216 次**，最大 **57.42ms**、平均 **0.669ms**、≥100ms **0 次**。但当时没有业务压测，只能证明参数生效，**不能用于归因**。
- 应用监控：`jstat -gcutil` 149 行、`jstat -gc` 58 行、MySQL 960 行，文件均有效；无 JTL、无 summary、无 JMeter GC 文件。
- 失败点：`out/jmeter_perf01c_100.out` 报 `Not able to find Java executable or version`。`jmeter.bat` 用 `java -version` 输出第 3 个字段识别版本，而全局 `JAVA_TOOL_OPTIONS` 额外插入 `Picked up JAVA_TOOL_OPTIONS: ...`，干扰版本解析。
- 判定：**采集轮环境失败，不计入 PERF-01 证据**。下一轮须将安全点参数限定到应用 JVM，不能全局 export 后调用 JMeter 批处理；脚本修复与重跑延期。
- 证据：`evidence/service_perf01c.log`、`jmeter_perf01c_ERROR.txt`、`jstat_perf01c_gcutil.txt`、`jstat_perf01c_gc.txt`、`mysql_perf01c.txt`、`cpu_perf01c.csv`。

## 18. PERF-01 专项第二轮（tag=perf01d，脚本修复后 · 长尾未复现）

- 变更：`retest.sh` 加 `--safepoint`（`-XX:+PrintGCApplicationStoppedTime -XX:+PrintGCDateStamps` 仅命令行传入应用 JVM）+ 脚本开头 `unset JAVA_TOOL_OPTIONS` + JMeter GC 监控（`jps` 定位 + `jstat -gcutil 5s`）。
- 参数：`S2_mixed.jmx`，100 线程 × think=300ms × ramp=30s × duration=420s，预热 120s，同机应用 + MySQL + JMeter。
- 结果：稳态 **96,084 请求 / 321.1 TPS / fail 0**；`stat_all` 1/1/2/5ms、`purchase_page` 3/4/5/17ms、`user_list` 2/2/3/19ms（p50/p95/p99/max）。全段最大 **19ms**；**≥100ms 0 条、≥500ms 0 条（长尾未复现）**。
- 安全点（应用）：稳态内 **285 次、最大 4.4ms、≥50ms 0 次**；全程 684 次，最大 **61.8ms 出现在 15:28:24 启动阶段**（JTL 起始 15:28:43），与压测无关。
- 应用 GC：`jstat -gcutil` 88 行，FGC 2→2、GCT 0.102→0.699s（0.158%）；`jstat -gc` 15 行，OU 13→61MB。
- JMeter GC：`jstat -gcutil` 87 行，FGC 恒 1、GCT 0.084s，无 Full GC 跳变。
- MySQL：86 采样，`Threads_connected` 恒 11、`Threads_running` max 7、锁等待 Δ0、物理读 Δ22、Questions Δ116,358 → 无锁/IO/查询尖峰。
- 整机 CPU：109 样本，均值 **3.9%**、峰值 **10.9%**（perf01 同参数轮为 6.4% / 45.6%）。
- 判定：**环境本轮干净、无长尾可归因**。perf01 复现轮与 perf01d 未复现轮 TPS 接近（323.6 vs 321.1），差异在整机负载（峰值 45.6% vs 10.9%）→ 与前轮结论一致，维持 **同机抢争/调度延迟为主候选（未单独证认）**；应用 GC、JMeter GC、MySQL 锁/IO、应用安全点在本轮同样无证据。
- 频率记录：100 线程 × think=300 短轮至今 6 次复现（S2_100 两轮、CAP 一轮、FIX、FIX2、perf01）/ 7 次执行；S3 60min（160 TPS）0 次 ≥500ms。
- 证据：`evidence/summary_perf01d.txt`、`cpu_perf01d.csv`、`jmeter_gcutil_perf01d.txt`、`safepoint_perf01d.txt`（安全点摘录）、`jstat_perf01d_gcutil.txt`、`jstat_perf01d_gc.txt`、`mysql_perf01d.txt`、`digest_perf01d.txt`；原始 `out/perf01d_100.jtl`、`out/perf01d_cpu.csv`。

## 19. 10 万行放大档（tag=scale10x，2026-12-20 · 数据量敏感性）

- 变量：仅 `purchase_order` 行数 10,008 → **100,008**（`seed_perf_100k.sql`，状态 0~4 = 20000×4 + 20008）；其余同 FIX2（`S2_mixed.jmx`、think=0、ramp=30、duration=300、预热 120s、50 / 100 线程）。`--rows 100000` 由 `retest.sh` 自动切 seed、校验行数与冒烟 total（`out/seed_scale10x.txt`：po_rows=100008，状态分布全对；单条 `INSERT…SELECT` 5.3s 属灌数，计入 digest 不算压测负载）。

| 指标 | 50 线程 1 万（FIX2） | 50 线程 10 万 | 变化 | 100 线程 1 万（FIX2） | 100 线程 10 万 | 变化 |
|---|---|---|---|---|---|---|
| TPS | 5830.1 | **6039.8** | +3.6% | 6085.4 | **6322.3** | +3.9% |
| 稳态样本 n | — | 1,086,415 | — | — | 1,137,388 | — |
| stat_all p95 / p99 (ms) | 2 / 3 | 1 / 2 | — | 1 / 3 | 1 / 4 | — |
| purchase_page p95 / p99 (ms) | 27 / 45 | 25 / 39 | -7.4% / -13.3% | 67 / 132 | 54 / 106 | -19.4% / -19.7% |
| user_list p95 / p99 (ms) | 25 / 41 | 23 / 36 | -8.0% / -12.2% | 66 / 132 | 52 / 102 | -21.2% / -22.7% |
| fail | 0 | **0** | — | 0 | **0** | — |

- 稳态 max：50 档 stat 245 / purchase 383 / user 276ms；100 档 168 / 585 / 540ms（purchase、user 各偶发单条 >500ms，属 PERF-01 已知形态，0 错）。
- SQL digest（`evidence/digest_scale10x.txt`，8 条合计 4,534.6s）：
  - 延迟关联分页 2,174,676 次 / 1.91ms / 4,161.3s = **91.8%**（FIX2：2,108,298 次 / 1.98ms / 4,177.0s）→ 单位成本未随行数上升；
  - `countQuery` **3,424 次 / 44.15ms / 151.2s = 3.3%**（FIX2：2,777 次 / 28.82ms / 80.0s = 1.8%）→ 单次 ×1.53（行数×10 + 满载 CPU 竞争），5s 缓存把调用压到 ≈5.4 次/s，仍非瓶颈；
  - `user_list` 724,864 次 / 0.16ms / 115.3s；`sys_user` count 120 次 / 23.53ms / 2.8s（每 5s 缓存刷新）；
  - 调度器 `listAll()` 全表 JOIN **7 次 / 447.5ms / 3.1s = 0.07%**（FIX2 15 次 / 23.4ms）→ 单次耗时随行数明显放大（×19），因 60s 一次才不显；**唯一需记的随行数超线性项**，行数或频次再涨需改分批；
  - 背景写入：`OrderTimeoutScheduler` 批量关单 **18,888 单**（UPDATE 18,888 / 0.25ms / 4.8s；COMMIT 18,888 / 4.81ms / 90.8s），因 seed 的 status=0 单为旧时间；清理窗口 15:53:19–15:57:15，与 50 档预热 + 稳态前 137s 重叠（100 档无）。50 档仍有 TPS +3.6%、p95 25ms，结论未受影响；下次可在 seed 用当前时间或等扫完再开压。
- 监控：`jstat -gc` 22 行 / 630s：OC 152→409MB、OU 13→238（max 261）MB、FGC 2→4、GCT 2.065s = **0.328%**；`jstat -gcutil` 130 行：O% max 83.8%；JMeter `-gcutil` 66 行 FGC 1→1、GCT 0.849s；MySQL 121 样本：`Threads_connected` 恒 11（池 10+1）、`Threads_running` max 12、锁等待 Δ0、**物理读 Δ0**、逻辑读 Δ311,171,324、Questions Δ3,017,516。**本轮未采整机 CPU**（retest.sh 无 CPU 采样），A4 该轮无 CPU 数据。
- 判定：**10 倍行数无容量/延迟恶化**（TPS 变化在 ±4% 噪声内、p95 反降 7–21%、fail 0、GC 0.33% 远低于 5%、无锁/无物理读）→ 结论为「**数据量放大无塌陷（在 buffer pool 可容纳范围内）**」：100,008 行 ≈27.6MB < buffer pool 128MB，全程命中内存。
- 局限（写报告保留）：① `page=${__Random(1,500)}` 未改 → 最深受影响的是前 10,000 行（offset ≤ 9,980），**深翻页未验证**；② 物理读 Δ0 → 未触到内存/IO 边界，结论不覆盖「表超出 buffer pool」；③ 整机 CPU 未采；④ 50 档有调度器批量关单背景（见上）。
- 证据：`out/summary_scale10x.txt`、`evidence/digest_scale10x.txt`、`out/seed_scale10x.txt`、`out/jstat_scale10x.log`、`out/jstat_gc_scale10x.log`、`out/jmeter_gcutil_scale10x.log`、`out/mysql_scale10x.log`、`out/service_scale10x.log`；原始 `out/scale10x_50.jtl`、`out/scale10x_100.jtl`（不入 git）。跑完已恢复 10,008 行。

## 20. 深翻页档（tag=deep10x，2026-12-20 · 10 万行 + page 1–5000）

- 变量：`purchase_order` 100,008 行（同 §19），`S2_mixed.jmx` 的 page 上限 500 → **5000**（`bash retest.sh --rows 100000 --max-page 5000`；随机 1–5000，平均 offset ≈5 万行、最深 ≈99,980）；其余同前（think=0 / ramp=30 / 300s / 预热 120s / 50、100 线程）。业务基线仍以 page 1–500 的 §19 为准，本轮是**最坏深翻页口径**。

| 指标 | 50 线程 1–500（scale10x） | 50 线程 1–5000（deep10x） | 变化 | 100 线程 1–500（scale10x） | 100 线程 1–5000（deep10x） | 变化 |
|---|---|---|---|---|---|---|
| TPS | 6039.8 | **1121.3** | **-81.4%** | 6322.3 | **1116.6** | **-82.3%** |
| 稳态样本 n | 1,086,415 | 201,753 | — | 1,137,388 | 200,984 | — |
| purchase p50 / p95 / p99 (ms) | 10 / 25 / 39 | **58 / 103 / 145** | — | 19 / 54 / 106 | **113 / 216 / 311** | — |
| user p50 / p95 / p99 (ms) | 8 / 23 / 36 | **44 / 88 / 128** | — | 17 / 52 / 102 | **99 / 201 / 289** | — |
| stat p50 / p95 / p99 (ms) | 0 / 1 / 2 | **0 / 1 / 53** | — | 0 / 1 / 4 | **0 / 1 / 186** | — |
| fail | 0 | **0** | — | 0 | **0** | — |

- 拐点：50→100 档 TPS **1121.3 → 1116.6（-0.4%）**、purchase p95 103→216（+110%）、user p95 88→201（+128%）→ 命中拐点判据，**拐点前移到 50 线程，深翻页容量 ≈1.1k TPS**。
- 长尾：50 档 purchase ≥100ms 7,096 条（占 5.9%）、≥500ms 0；100 档 purchase ≥100ms 92,272（76.5%）、≥500ms 85（0.07%），user ≥500ms 14；max 793 / 634ms；**fail 0**（steady 全 200）。
- SQL digest（**`digest_deep10x.txt` 与 scale10x 累计未清表；以下为本轮增量 = deep10x − scale10x**，6 条可比项合计 5,791.8s）：
  - 延迟关联分页 **398,433 次 / 14.25ms / 5,676.6s = 98.0%**（1–500 档 1.91ms → **×7.5**，随 offset 近线性增长）；
  - countQuery 2,015 次 / 17.97ms / 36.2s = 0.63%；user_list 132,774 次 / 0.17ms / 22.2s = 0.38%（自身 SQL 没变慢）；
  - 背景：调度器关单 14,520 单（UPDATE 3.4s + COMMIT 47.9s）、seed INSERT 1 次 5.5s。
- 连带影响：`user_list`（p95 88/201ms）与 `stat_all`（p99 53/186ms）自身 SQL 很轻，但共享 Hikari 10 连接与 DB CPU，被分页排队拖慢 → 级联延迟，不是它们自身回归。
- 资源：jstat -gc 21 行 / 600s：OC 143→307MB、OU 13→103（max 106）MB、FGC 2→3、GCT 1.147s = **0.191%**；O% max 74.9%；MySQL 121 样本：连接恒 11、running max 12、**锁等待 Δ0、物理读 Δ0**（仍全在 buffer pool）、逻辑读 Δ458.5M、Questions Δ621,100。无 GC / IO / 锁证据，瓶颈就是单条分页 SQL 的 offset 扫描。
- 判定：**深翻页（page 1–5000）把同机容量从 ≈6.1k 压到 ≈1.1k TPS（-82%），50→100 档不再扩展**；性质同 PERF-03 残余项（offset 分页固有成本），属**设计限制、非代码缺陷**。产品建议：限制最大翻页深度或改 Keyset/游标分页；本次未改代码。
- 证据：`out/summary_deep10x.txt`、`evidence/digest_deep10x.txt`（累计值，增量算法见上）、`out/seed_deep10x.txt`、`out/jstat_deep10x.log`、`out/jstat_gc_deep10x.log`、`out/jmeter_gcutil_deep10x.log`、`out/mysql_deep10x.log`、`out/service_deep10x.log`；原始 `out/deep10x_50.jtl`、`out/deep10x_100.jtl`。DB 跑后停在 100,008 行，待灌回 `seed_perf.sql`（10,008）。

## 21. S6-confirm 确认/自动派车（2026-12-20 · `plan/S6_confirm.jmx` + `seed_perf_confirm.sql`）

- 补 §14 排除的「确认/自动派车」：`seed_perf_confirm.sql` 0.3s 灌 5,000 张 `S6C-000001..005000`（`order_status=0`、`payment_status=1`，各带 1 条明细 goods_id=1 金枕头榴莲 4.0℃ ×10 件×16.00）；JMX 每迭代：`GET /purchase/page?keyword=S6C-xxxxxx&size=1` 取 id → `PUT /purchase/update {"id":..,"orderStatus":1}`（0→1 走 `confirmOrderAutoTask` 同事务：写 `transport_task` + `customs_declaration` + 订单状态）。全局递增序号每轮消耗 1 张。
- 前置依赖（实测满足）：启用路线 17、闲置车辆 10、在岗司机 10（中国籍 5）；confirm 不改车辆/司机状态（可重复选中），不改库存。
- 单线程 × 60s × think300（clean 基线，`out/s6c_t1.jtl`）：181 样本 = 登录 1 + 业务 180，**Err 0**；confirm_find_id 90 / p50 14 / p95 16 / p99 18 / max 21ms；po_confirm 90 / p50 21 / **p95 23** / p99 26 / max 35ms，avg 20.6ms；DB：S6C status=1 90、task 90、declaration 90 一致。
- 5 线程 × 60s × think300（基线档，`out/S6_confirm.jtl`）：858 样本 = 登录 5 + 业务 853，14.3 req/s（≈7.1 次确认/s）、**Err 2 (0.23%)**；confirm_find_id 428 全成（p95 20ms）；po_confirm 425 = 423 成 + **2 失败**（p95 41ms、p99 92ms；成功样本 avg 21.9ms）。
- 失败 2 条（均业务 `code=409`，`evidence/s6confirm_dup_errors.txt`）：
  - `16:32:24` `Duplicate entry 'CD20261220163224098' for key 'customs_declaration.uq_declaration_no'`
  - `16:32:30` `Duplicate entry 'CD20261220163230452' for key 'customs_declaration.uq_declaration_no'`
  - 根因：`AutoDispatchServiceImpl.createDeclarationForOrder` 报关单号 = `CD` + 秒级 `yyyyMMddHHmmss` + `nextInt(1000)`；同秒并发不同订单撞唯一键 → `GlobalExceptionHandler` 409 通用文案、确认事务整体回滚（订单仍 0、无 task/declaration）。**并发缺陷，非性能瓶颈**；同类风险 `task_no = T + 毫秒 + nextInt(100)` 概率低但非零。（30s 试跑 `out/s6c_probe.jtl` 210 确认 0 撞，属概率事件；60s 撞 2 次。）
- DB 核对（5 线程跑完）：S6C status=1 423 / status=0 4577、transport_task 423、customs_declaration 423；status=1 且 payment_status≠1 = 0 → 失败**整单回滚、无孤儿**。
- SQL 摘要（`evidence/digest_s6confirm.txt`，跑前已 TRUNCATE）：确认写路径 insert task 0.49ms、update order 0.24ms、insert declaration 0.19ms（各 425 次）；主要耗时 countQuery 3.5s、COMMIT 2.0s、**sys_audit_log insert 1.8s（425×4.21ms）**、分页查询 1.5s、明细查询 1.5s。
- 判定：**确认/派车链路可压、单线程基线可用**（同事务一致、p95 23ms）；**5 线程暴露并发缺陷（2/425 = 0.47%，撞报关单号唯一键）待修**；修复建议：declaration_no 改毫秒+3~4 位随机或冲突重试，409 文案可重试提示，补并发 confirm 用例（未改代码，待确认）。本场景未参与容量/拐点。
- 收尾：跑完已 `seed_perf.sql` 恢复 10,008 行、`S6C-%` 清零；两 seed 脚本清理段都加了 `S6C-%`；`retest.sh` 已加跑前 `TRUNCATE performance_schema.events_statements_summary_by_digest`（v2.4）。
- 证据：`evidence/S6_confirm_summary.txt`、`evidence/digest_s6confirm.txt`、`evidence/s6confirm_dup_errors.txt`；`out/S6_confirm.jtl`、`out/s6c_t1.jtl`、`out/s6c_probe.jtl`、`out/service_s6confirm.log`。

## 22. BUG-161 修复复跑：确认/自动派车（2026-12-20 · 5 线程 × 60s 零错）

- 修复（`03-source-code/.../AutoDispatchServiceImpl.java`）：新增 `public static String nextNo(String prefix)` = 前缀 + `yyyyMMddHHmmssSSS` 毫秒时间戳 + 4 位 `AtomicInteger` 循环序列（`Math.floorMod(seq++, 10000)`）；`task_no`（T）、`declaration_no`（CD）统一改走 `nextNo`，替换「秒级时间戳 + `ThreadLocalRandom`」「毫秒 + 2 位随机」。同进程内同毫秒并发生成必不重号（>10,000 次/毫秒才可能循环）。
- 新增白盒回归 `03-source-code/src/test/java/com/example/coldchain/whitebox/OrderNoGeneratorTest.java`：格式断言（CD/T + 21 位数字）+ 8 线程 × 100 并发生成 CD/T 各 800 个无重复；`mvn -o -Dtest=OrderNoGeneratorTest test` → Tests run 2, Failures 0, Errors 0。
- 重新打包 `mvn -q -o -DskipTests package`（jar 16:40）→ 起 8086 → `seed_perf_confirm.sql`（5,000 张 `S6C-%`，`purchase_order` 共 15,008 行）→ `TRUNCATE ...digest` → 同参数复跑 `S6_confirm.jmx`（5 线程 × 60s × think300 ramp10，`out/S6_confirm_fix.jtl`）。
- 结果：842 样本 = 登录 5（p50 99/p95 626ms）+ `confirm_find_id` 419 全成（p50 13/p95 20/p99 23ms）+ `po_confirm` 418 全成（p50 24/**p95 33**/p99 45/max 156ms，avg 25.2），**Err 0（0.00%）**；14.0 req/s ≈ **7.0 次确认/s**（与修复前 7.1/s 持平，性能无变化）。
- DB 核对：S6C `order_status=1` = **418**、`transport_task` 418、`customs_declaration` 418、`status=1 且 payment_status≠1` = 0；服务日志 `out/service_s6confirm2.log` Duplicate entry / Exception / ERROR 计数 **0** → 修复前 2/425（0.47%）撞号消失。
- SQL 摘要（`evidence/digest_s6confirm_fix.txt`，跑前清表）：写入仍轻（insert task 0.27ms、update order 0.22ms、insert declaration 明细未进前 13）；大头 countQuery 418 次 / 7.81ms / 3.3s（左 join 扫 1250 万行，在 1 万行表上随数据量退化）、COMMIT 2,306 次 8.0s、**sys_audit_log 418 次 4.5ms / 1.9s**、明细查询 836 次 1.69ms / 1.4s、分页查 id 419 次 3.16ms / 1.3s。
- 判定：**BUG-161 修复有效、确认/自动派车 5 线程 60s 零错基线可交付**（p95 33ms，14.0 req/s）；修复前基线失败率 0.47% 归因为单号生成缺陷，修后不再复现。仍单线程/低并发场景，不参与容量结论。
- 收尾：跑完已 `seed_perf.sql` 恢复 10,008 行、`S6C-%` 清零；8086 已停。
- 证据：`evidence/S6_confirm_fix_summary.txt`、`evidence/digest_s6confirm_fix.txt`；`out/S6_confirm_fix.jtl`、`out/service_s6confirm2.log`（本地）。

## 23. BUG-161 配套收尾：409 文案可重试 + 接口层并发确认回归（2026-12-20）

- 409 文案（`GlobalExceptionHandler.handleDataIntegrityViolation`）：`Duplicate entry` 类唯一键冲突单独返回「数据已存在或正在被并发处理，本次操作未生效，请稍后重试」；外键等其它完整性约束保留原文案「该记录被其他数据引用或违反数据约束…」。新增白盒 `GlobalExceptionHandlerTest` 2 例（Duplicate entry 含「稍后重试」；外键保留原文案）→ `mvn -o -Dtest=GlobalExceptionHandlerTest,OrderNoGeneratorTest test` **4/4 通过**；接口自动化 Excel 204 条只断言 `$.code=409`、不断言文案，不受影响。
- 接口层并发回归：新增 `01-api-automation/testcases/test_confirm_concurrent.py`（脚本模式，lazy 连库、跑完按前缀 `CNF<时间戳>*` 清理）——资源自检（启用路线/温控覆盖 4.0℃ 闲置车辆≥2/在岗司机≥2 含中国籍≥2）→ 每轮造 80 张待确认已支付订单（含明细）→ 80 线程 Barrier 同时 `PUT /purchase/update {"orderStatus":1}` → 断言全 `code=200`、DB 80=80=80、`task_no`/`declaration_no` 去重 80/80。挂入 `run.py --suite confirm`（`--suite all` 同步执行）。
- 实跑（新 jar 8086 + `transport_perf`，默认 80 并发 × 2 轮）：第 1 轮 80/80 成功、task 80、declaration 80、单号去重 80/80、0.60s（133 次/s）；第 2 轮 80/80、0.28s（284 次/s）；**2 轮 × 80 全部通过、rc=0**；清理 4 表各 160 条，DB 回到 10,008 行。复现力依据：旧实现 k 个同秒并发撞号概率 ≈ 1-exp(-k(k-1)/2000)，k=80 约 96%/轮、2 轮 ≈99.8%。
- 收尾：8086 已停；`01-api-automation` 204 条 Excel 口径不变（并发脚本为脚本模式，不计入 204）。

## 24. CI 集成排错：缓存写失效（TC-STAT-004）+ Maven Central 429 镜像（2026-12-20）

- 现象（GitHub Actions 公共 API 拉日志查实）：
  - **run 54~61**（`d457ec4` 起，12-17 首次转红）：`[6/7] 接口自动化` 稳定红 1 条 **TC-STAT-004** —— `AssertionError: API 与 DB 不一致：$.data.taskCount = 14（API），DB = 17；select count(*) from transport_task where deleted = 0`，白名单外失败 203/204。最近一次全绿是 run 53（`e2d6dc5`）→ 与 PERF-02/03 缓存上线同批。
  - **run 62**（`2252a74`）：更早的 `[2/7] 构建 + 单测 + 覆盖率` 就失败 —— `spring-boot-maven-plugin:2.7.18` 从 `repo.maven.apache.org` 取不到，`status code: 429 Too Many Requests`，脚本重试 3 次全 429（setup-java 缓存命中但本地仓库未含该插件 pom）；同刻 quality-gate job 绿。
- 根因：PERF-02（`StatController` `/stat/all` 快照）与 PERF-03（`PurchaseOrderServiceImpl` 分页 total）两处 5s TTL 缓存**写后不失效**。用例先建/删任务再立即调 `/stat/all` 与 DB 交叉比对，读到旧快照 → 稳定差 3。属性能优化的行为副作用（此前只记录「最多滞后 5s」未落测试口径），非环境抖动。
- 修复（缓存写失效）：新增 `03-source-code/.../common/CountCacheEvictInterceptor.java`（MyBatis `Executor.update` 插件）——`SysUserMapper` / `GoodsMapper` / `PurchaseOrderMapper` / `PurchaseOrderItemMapper` / `TransportTaskMapper` 任一写语句成功后，清 `StatController.clearStatAllCache()` 与 `PurchaseOrderServiceImpl.clearCountCache()`；两处缓存字段改 static；读路径的 5s 缓存与压测收益不变。新增白盒 `CountCacheEvictInterceptorTest` 2 例（映射清单/不相关 mapper）。
- 修复（CI 429）：`.github/workflows/ci.yml` 三个 job 安装 JDK 后加一步写 `~/.m2/settings.xml`，把 `central` 镜像到 Google 托管的 Central 全量镜像（`https://maven-central.storage-download.googleapis.com/maven2/`，备选阿里云 `https://maven.aliyun.com/repository/public`）；只影响 CI，不动本机仓库。YAML 解析校验通过。
- 本地验证：`mvn -o test` **89 个（88 通过 / 1 跳过 / 0 失败）**；`bash ci/pipeline.sh --fresh --skip-ui`（本地 transport_ci）**全 7 步通过、接口 204/204 全过**（修复前同链路 203/204），8085 已停。云端 429 需等下次推送后在 Actions 验证。
- 证据：`evidence/ci_rerun_20261220.txt`（含 run 62 / run 54~61 日志摘录与本地复跑输出）；`03-source-code/ci/out/_local_rerun.log`（本地，忽略）。
- 教训：性能优化引入的行为变更（TTL 滞后）必须同步进一致性用例口径，否则 CI 会以「稳定红 1 条」的形态暴露，且烧掉 8 次运行才被追到根因。

## 25. 方案A 落地：分页深度上限（2026-12-20 · page·size ≤ 10000，超限 400）

- 代码（`03-source-code/.../service/impl/PurchaseOrderServiceImpl.java`）：
  - 新增 `public static final int MAX_OFFSET = 10000`；`page()` 在归一化（`page>=1`、`size` 1~200）之后校验 `(long) p * s > MAX_OFFSET` → 抛 `IllegalArgumentException`（由 `GlobalExceptionHandler` 统一转业务 400），文案：`最多可翻至第 N 页（前 10000 条，当前每页 S 条），请用关键词或状态筛选缩小范围`，**校验在查库前**（`verifyNoInteractions` 证明不触发 count/page SQL）。
  - 返回体新增 `maxPage`（`MAX_OFFSET / size`；size=20 → 500、size=200 → 50），契约仍兼容旧键 `{total,page,size,pages,list}`。
  - 目的：10 万行下 page 1–500 档 6k TPS 保留为业务口径；page>500 不再可达，深翻页档（原 1.1k TPS、-82%）从「打穿容量」变为 400 拒绝。
- 前端（`static/purchase.html`）：`pagination.maxPage` 取自接口；下一页在 `page >= maxPage` 时禁用；`pages > maxPage` 时页脚显示提示「仅支持翻至第 N 页（前 N*size 条），更靠后的数据请用关键词或状态筛选」；业务拒绝时 toast 直接展示后端 `msg`；`goPage` 双重守卫。
- 用例/脚本：
  - 白盒新增 `whitebox/PageDepthLimitTest.java` 4 例：500/20 边界允许（offset 9980、maxPage 500）、501/20 拒绝且不查库、size=200 时 50 允许/51 拒绝、归一化先于判断（size=99999→200）+ `Integer.MAX_VALUE` 溢出防护。
  - `04-test-docs/08-脚本/05-回归复验/verify_rq04_06_api.py`：A2 键集加 `maxPage`；新增 A13/A13b 边界允许、A14/A14b 超限 400+文案、A14c 极大 page 溢出防护、A15 归一化顺序；A8 越界空列表在总页数超上限档时改为由 A14 覆盖。
  - `02-ui-automation/script/test_21_rq04_paging.py` I3：越界页改为 `pages+1`（深度上限内仍空列表）；新增 501/20 业务 400 与「最多可翻至第 500 页」文案断言。
  - `06-performance/retest.sh`：`--max-page > 500` 打 WARN（仅用于验证拒绝，非有效容量档）；头注释同步。
- 验证（功能）：
  - `mvn -o test`：**95（94 通过 / 1 跳过 / 0 失败）**（新增 4 例全过）；
  - `bash ci/pipeline.sh --fresh --skip-ui`：**7 步全过、接口 204/204**、单测 94/1/0、jar 重建成功。
- 复测（10 万行 page 1–500，`--rows 100000 --max-page 500`）：
  - **首轮 pagecap 被背景写污染（作废）**：50 档 433.3 TPS / purchase p95 241ms、100 档 2507.9 TPS / p95 205ms。根因：`seed_perf_100k.sql` 的 status=0 行 `order_time` 为 90 天前，服务启动 1 分钟后 `OrderTimeoutScheduler` 逐单取消 **18,888 单**（UPDATE/COMMIT）；BUG-162 新增的 `CountCacheEvictInterceptor` 在每次写后 `clearCountCache()` → 压测期间分页 total 缓存持续失效，`SELECT COUNT(*) FROM purchase_order` 被调 **24,229 次 / avg 95.13ms / 2,304.9s**，连接池被打满（100 档 p95 仍 205ms）。此前 scale10x 未受影响是因为当时还没有写失效拦截器。
  - **修复种子（`seed_perf_100k.sql`、`seed_perf.sql`）**：status=0 行写 `payment_status=1`（已支付待确认，调度器不再超时关单；读路径字段与查询筛选/排序无关）。复跑 `pagecap2` 服务日志 **0 次自动关闭**：
    | 档位 | TPS | stat_all p95 | purchase_page p95 / p99 | user_list p95 | fail | 对比 scale10x（方案A前） |
    |---|---|---|---|---|---|---|
    | 50 线程 | **5100.9** | 2ms | **33 / 60ms** | 30ms | 0 | 6039.8 TPS、p95 25ms（-15.5%） |
    | 100 线程 | **5072.4** | 2ms | **94 / 224ms** | 92ms | 0 | 6322.3 TPS、p95 54ms（-19.8%） |
  - pagecap2 监控：GC 0.510%（GCT 3.369s/660s）、O% max 86.6%、物理读 Δ0、锁等待 Δ0、`Threads_connected` 恒 11；digest：分页 SQL 主查询占 DB 时间大头、`countQuery` 2,863 次 / 96.66ms / 276.7s（TTL 到期并发穿透，量级与 v2.4 记录的 2,777 次一致）；无调度器写。
  - 判定：**本机当前状态（同轮 diag1 1 万行 50 档仅 3865 TPS、p95 42ms）下 page 1–500 仍保持 5.1k 档、p95 33/94ms、0 错；未回落到深翻页 1.1k 档**；较 scale10x 的 16–20% 降幅归因同机负载/状态（同日 scale10x 时 6.0–6.3k），非本次改动路径（有效请求多一次整数比较，400 路径不查库）。局限：100 档 p95 高于 scale10x，未重跑同刻 1 万行 300s 对照组；深翻拒绝路径未单独做吞吐压测（无需，白盒已证不查库）。
  - 证据：`evidence/digest_pagecap2.txt`、`out/summary_pagecap2.txt`、`out/retest_pagecap2_console.log`、`out/service_pagecap2.log`、`out/jstat_pagecap2.log`、`out/mysql_pagecap2.log`（污染轮：`evidence/digest_pagecap.txt`、`out/summary_pagecap.txt`）；`out/diag1` 汇总 `out/summary_diag1.txt`。
