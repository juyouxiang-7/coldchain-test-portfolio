-- ============================================================
-- coldchain 压测数据灌入脚本（只对 transport_perf 执行）
--   mysql --default-character-set=utf8mb4 -h127.0.0.1 -uroot transport_perf < seed_perf_100k.sql
-- 10 万行放大档造数：清残留 -> 插 100,000 行 -> ANALYZE + 校验（期望 100008）
-- 注意：这是压测库专用脚本，切勿对 transport_ci / transport_db 执行
-- ============================================================

-- 1) 清历史残留（旧 BATCH 用例数据 / 旧 PERF 造数，保证可重复执行）
DELETE FROM purchase_order_item WHERE order_no LIKE 'BATCH%';
DELETE FROM purchase_order      WHERE order_no LIKE 'BATCH%';
DELETE FROM purchase_order      WHERE order_no LIKE 'PERF-%';
DELETE FROM purchase_order      WHERE order_no LIKE 'S6-%';    -- S6 写链路基线造出的单据（无明细/任务，直接删）
DELETE FROM customs_declaration WHERE order_no LIKE 'S6C-%';   -- S6 确认/派车场景（seed_perf_confirm.sql）残留
DELETE FROM transport_task      WHERE order_no LIKE 'S6C-%';
DELETE FROM purchase_order_item WHERE order_no LIKE 'S6C-%';
DELETE FROM purchase_order      WHERE order_no LIKE 'S6C-%';

-- 2) 灌 100,000 行：order_status 按 0~4 各 20,000 行；金额 1000~10000 随机；order_time 落在近 90 天
INSERT INTO purchase_order
  (order_no, supplier_id, warehouse_id, total_amount, currency, order_status, order_time, remark)
SELECT CONCAT('PERF-', LPAD(n, 8, '0')),
       s.id, w.id, ROUND(1000 + RAND()*9000, 2), 'CNY',
       MOD(n, 5), DATE_SUB(NOW(), INTERVAL MOD(n, 90) DAY), 'PERF'
FROM (
  SELECT a.N + b.N*10 + c.N*100 + d.N*1000 + e.N*10000 AS n
  FROM      (SELECT 0 N UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9) a
     CROSS JOIN (SELECT 0 N UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9) b
     CROSS JOIN (SELECT 0 N UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9) c
     CROSS JOIN (SELECT 0 N UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9) d
     CROSS JOIN (SELECT 0 N UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9) e
) nums
JOIN (SELECT id, ROW_NUMBER() OVER (ORDER BY id)-1 rn, COUNT(*) OVER () cnt FROM supplier)  s ON s.rn = MOD(nums.n, s.cnt)
JOIN (SELECT id, ROW_NUMBER() OVER (ORDER BY id)-1 rn, COUNT(*) OVER () cnt FROM warehouse) w ON w.rn = MOD(nums.n, w.cnt);

ANALYZE TABLE purchase_order;

-- 3) 校验：期望 po_rows = 100008（8 种子 + 100000），初始 order_status 0/1/2/3/4 = 20000/20000/20000/20008/20000
--    （8086 启动 1 分钟后调度器会把 status=0 的 20000 条改成 4 → 0=0 / 4=40000，正常行为）
SELECT COUNT(*) AS po_rows FROM purchase_order;
SELECT order_status, COUNT(*) AS cnt FROM purchase_order GROUP BY order_status ORDER BY order_status;
