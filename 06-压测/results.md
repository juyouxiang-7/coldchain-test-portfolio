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
| `Questions` | 1,149,222 → 2,491,880（Δ1,342,658 / 593s ≈ **2,264 QPS**） | 与 TPS ~1,000 × 2.2 SQL/请求吻合 |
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
7. digest 累计调用次数比 `stat_all : purchase : user ≈ 2 : 3 : 1`，与 S2 稳态实测 20/60/20 不符（待复核，不影响 SQL 排名）。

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
