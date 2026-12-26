# S1/S2 压测门槛（thresholds）

> 2026-12-17。门槛在加压**之前**写死，跑完不回头改。
> 基线数据来源：`out/S1_stat_all.jtl`（S1 基准，1 线程 × 100 次，8086 + transport_perf，purchase_order 10008 行）。

## S1 基线（stat_all）

| 项 | 值 |
|---|---|
| 请求 | 100，成功 100，失败 0 |
| p50 / p95 / p99 | 7 / 8 / 9 ms |
| avg / max | 6.7 / 9 ms |

**门槛推导**：`p95 门槛 = max(基线 p95 × 5, 500ms) = max(40, 500) = 500ms`（500ms 为可感知上限兜底，沿用 04-test-docs 口径）。

## 放行门槛（对应方案 9.2 验收单）

| 编号 | 验收项 | 阈值 | 判定 |
|---|---|---|---|
| A1 | 业务峰值：S2 10 线程档（≈5 QPS） | p95 ≤ 500ms 且错误率 = 0 | 必过 |
| A2 | 混合 50 并发（S2 50 线程档） | p95 ≤ 1s 且错误率 ≤ 0.5% | 必过 |
| A3 | 长稳 ≥ 1h（S3） | 后 15min p95 ≤ 前 15min ×1.2，无新错误类型 | 必过 |
| A4 | 资源安全 | CPU < 80%；GC 停顿 < 5%；慢 SQL 占比 < 1% | 必过 |
| B1 | 拐点 | 加一档 TPS 增幅 <10% 或 p95 同比涨 >50% | 记录 |

**档位（S2）**：1 / 5 / 10 / 20 / 50 / 100 线程；每档 duration=420s（前 120s 预热不计，后 300s 稳态窗口）；
ramp=30s，think=300ms；混合比例 首页 : 单据 : 权限 = 20 : 60 : 20。
**中止**：任一档错误率 > 1% → 该档作废，停止升档。

**错误分型（jtl 判定）**：业务断言失败（`failureMessage` 含 Assertion）｜超时（`responseCode`/`failureMessage` 含 SocketTimeout / timed out / Non HTTP response）｜HTTP 4xx/5xx（`responseCode` 数字）｜其他。
