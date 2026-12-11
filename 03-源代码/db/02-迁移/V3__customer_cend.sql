-- =============================================
-- V3: C 端客户体系 + C 端下单支持
-- 背景：为冷鲜跨境物流系统新增 C 端 H5（客户下单/跟踪/溯源）
-- 幂等性：表用 IF NOT EXISTS，ALTER 前先判断列是否存在（MySQL 8 语法）
-- =============================================
-- 目标库由执行方指定（pipeline 用 `mysql <库名> < 文件`）。
-- 这里不写 USE：写死库名会在换库（如 CI 的 transport_ui_nightly）时
-- 把语句执行到错误的库，而且是静默的，排查成本极高。

-- 1. C 端客户表（独立于后台员工账号 sys_user）
CREATE TABLE IF NOT EXISTS customer (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '客户ID',
    username VARCHAR(50) NOT NULL UNIQUE COMMENT '用户名',
    password VARCHAR(100) NOT NULL COMMENT '密码(BCrypt)',
    nickname VARCHAR(50) COMMENT '昵称',
    phone VARCHAR(20) COMMENT '手机号',
    email VARCHAR(100) COMMENT '邮箱',
    status TINYINT DEFAULT 1 COMMENT '状态：0-禁用，1-正常',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='C端客户表';

-- 2. 采购订单表补 customer_id（B 端创建的订单该列为 NULL，不影响原有功能）
SET @col_exists = (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='purchase_order' AND COLUMN_NAME='customer_id');
SET @ddl = IF(@col_exists = 0,
    'ALTER TABLE purchase_order ADD COLUMN customer_id BIGINT NULL COMMENT ''C端客户ID'' AFTER remark',
    'SELECT ''customer_id already exists''');
PREPARE stmt FROM @ddl; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 3. 测试账号不预置（BCrypt 哈希无法在 SQL 里可靠生成）：
--    部署后用 C 端注册页创建，建议注册 cuser / admin123 作为自动化测试固定账号
--    （演示环境口令，仅演示使用；实际基线数据由 03-基线数据/seed_baseline.sql 提供）
