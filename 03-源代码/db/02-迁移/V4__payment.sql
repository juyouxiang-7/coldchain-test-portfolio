-- =============================================
-- V4: 轻量结算 —— 订单支付状态
-- 方案：purchase_order 加 payment_status + pay_time
-- 幂等：ALTER 前判断列是否存在
-- =============================================
-- 目标库由执行方指定（pipeline 用 `mysql <库名> < 文件`），不写死 USE。

SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='purchase_order' AND COLUMN_NAME='payment_status');
SET @ddl = IF(@col_exists = 0,
    'ALTER TABLE purchase_order ADD COLUMN payment_status TINYINT DEFAULT 0 COMMENT ''结算状态：0-未支付，1-已支付，2-已退款'' AFTER customer_id',
    'SELECT ''payment_status already exists''');
PREPARE stmt FROM @ddl; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='purchase_order' AND COLUMN_NAME='pay_time');
SET @ddl = IF(@col_exists = 0,
    'ALTER TABLE purchase_order ADD COLUMN pay_time DATETIME NULL COMMENT ''支付时间'' AFTER payment_status',
    'SELECT ''pay_time already exists''');
PREPARE stmt FROM @ddl; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 历史订单（B 端录入的种子订单）视为已收款，避免确认被未付款校验挡住
UPDATE purchase_order SET payment_status = 1 WHERE payment_status = 0 AND order_status IN (1,2,3);
