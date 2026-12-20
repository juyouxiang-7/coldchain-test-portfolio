-- seed_perf_confirm.sql — S6 写链路补「确认 → 自动派车」场景造数
-- 预置 N 张「待确认且已支付」订单（order_status=0, payment_status=1），每张带 1 条明细：
--   supplier_id=1 / warehouse_id=1 / goods_id=1（金枕头榴莲，标准温度 4.0℃）/ 10 件 × 16.00 = 160.00
-- 依赖（库内已存在）：启用的运输路线；>=2 台闲置车辆（status=0，温控覆盖 4.0℃）；
--   >=1 名在岗司机 + >=1 名在岗中国籍司机（自动派车入境段用）。
-- 每轮确认消耗 1 张（0→1），不重复；N=5000 足够 5 线程 × 300s 以上（约 12 次/秒）。
-- 校验期望：S6C_orders=5000 paid=5000 pending=5000
SET SESSION cte_max_recursion_depth = 10000;

DELETE FROM customs_declaration WHERE order_no LIKE 'S6C-%';
DELETE FROM transport_task     WHERE order_no LIKE 'S6C-%';
DELETE FROM purchase_order_item WHERE order_no LIKE 'S6C-%';
DELETE FROM purchase_order      WHERE order_no LIKE 'S6C-%';

INSERT INTO purchase_order
  (order_no, supplier_id, warehouse_id, total_amount, currency, order_status, order_time, remark, payment_status, pay_time)
WITH RECURSIVE seq(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 5000)
SELECT CONCAT('S6C-', LPAD(n, 6, '0')), 1, 1, 160.00, 'CNY', 0, NOW(), 'S6 confirm seed', 1, NOW()
FROM seq;

INSERT INTO purchase_order_item (order_no, goods_id, goods_num, unit_price, subtotal)
WITH RECURSIVE seq(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 5000)
SELECT CONCAT('S6C-', LPAD(n, 6, '0')), 1, 10.00, 16.00, 160.00
FROM seq;

SELECT COUNT(*) S6C_orders, SUM(payment_status = 1) paid, SUM(order_status = 0) pending
FROM purchase_order WHERE order_no LIKE 'S6C-%';
