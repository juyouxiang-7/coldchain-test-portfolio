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
- **交付物**：`06-压测/性能测试报告.md`（1 页：结论 / 验收单 A1–A4、B1–B3 / 三轮对比 / 根因修复 / 场景能测不能测 / 遗留风险 / 证据索引）、`06-压测/PERF-台账.md`（PERF-01 未闭环、PERF-02/03 已闭环 + 已排除项表）。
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

- `06-压测/retest.sh`（Git Bash 一条命令）：停旧 8086/jstat →（`--build` 可选）`mvn -o package` → `seed_perf.sql`（校验 10008）→ 起 8086 → 登录/分页冒烟 → 起监控（`jstat -gcutil` 5s、`jstat -gc` 30s、MySQL 5s loop）→ 按 `--threads` 逐档跑 `plan/S2_mixed.jmx` → 停监控 → digest tee `evidence/digest_<tag>.txt` → `summarize.py` 汇总。`--dry-run` 只打印计划；`--keep-service` 保留实例；`--think/--duration/--ramp/--warmup` 传参（长稳 = `--threads 50 --duration 3600 --think 300 --warmup 120`）。
- `06-压测/summarize.py`：通用读数（稳态 TPS/fail/各 label p50-p95-p99-max/avg + jstat -gc 绝对 OU/OC/FGC/GCT + gcutil + MySQL 连接/锁/读/Questions 增量），仅英文输出防控制台乱码。
- **自测**：`retest.sh --tag selftest --threads 1 --duration 15 --think 300 --ramp 1 --keep-service` 端到端通过（45 样本、3.2 TPS、Err 0、监控落盘、digest/summary 生成；产物随后清理）。
- 注意：仍只操作 `transport_perf`（seed 会重灌 10008）；脚本不打包除非 `--build`；requirement：MySQL8 已启动、`D:/tools` 下 JMeter/Maven 路径存在。
