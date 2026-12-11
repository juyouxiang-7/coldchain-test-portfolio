-- =============================================
-- V5: 多角色 H5 —— 角色清理 + 业务表账号字段
-- 1) 删除闲置后台角色 SUPPLIER/RECEIVER 及其挂靠账号（用户已确认 2026-11-18）
--    VIEWER 保留：只读权限回归测试的对照组
-- 2) driver / supplier 表加 H5 登录账号字段
-- 幂等：所有操作先判断存在性
-- =============================================
-- 目标库由执行方指定（pipeline 用 `mysql <库名> < 文件`），不写死 USE。

-- ---------- 1. 角色清理 ----------
-- 1a. 删除挂靠在供货方/收货方角色下的后台账号（viewer1=榴莲供应商李总、warehouse1=超市采购张三）
DELETE FROM sys_user WHERE username IN ('viewer1', 'warehouse1');

-- 1b. 删除两角色的权限关联
DELETE rp FROM sys_role_permission rp
JOIN sys_role r ON rp.role_id = r.id
WHERE r.role_code IN ('SUPPLIER', 'RECEIVER');

-- 1c. 删除角色本体（幂等）
DELETE FROM sys_role WHERE role_code IN ('SUPPLIER', 'RECEIVER');

-- ---------- 2. 司机账号字段 ----------
SET @col = (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='driver' AND COLUMN_NAME='username');
SET @ddl = IF(@col = 0,
    'ALTER TABLE driver ADD COLUMN username VARCHAR(50) NULL UNIQUE COMMENT ''H5登录用户名'' AFTER nationality',
    'SELECT ''driver.username exists''');
PREPARE stmt FROM @ddl; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col = (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='driver' AND COLUMN_NAME='password');
SET @ddl = IF(@col = 0,
    'ALTER TABLE driver ADD COLUMN password VARCHAR(100) NULL COMMENT ''H5登录密码(BCrypt)'' AFTER username',
    'SELECT ''driver.password exists''');
PREPARE stmt FROM @ddl; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col = (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='driver' AND COLUMN_NAME='account_status');
SET @ddl = IF(@col = 0,
    'ALTER TABLE driver ADD COLUMN account_status TINYINT DEFAULT 0 COMMENT ''H5账号状态：0-未开通，1-正常，2-禁用'' AFTER password',
    'SELECT ''driver.account_status exists''');
PREPARE stmt FROM @ddl; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ---------- 3. 供应商账号字段 ----------
SET @col = (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='supplier' AND COLUMN_NAME='username');
SET @ddl = IF(@col = 0,
    'ALTER TABLE supplier ADD COLUMN username VARCHAR(50) NULL UNIQUE COMMENT ''H5登录用户名'' AFTER business_scope',
    'SELECT ''supplier.username exists''');
PREPARE stmt FROM @ddl; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col = (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='supplier' AND COLUMN_NAME='password');
SET @ddl = IF(@col = 0,
    'ALTER TABLE supplier ADD COLUMN password VARCHAR(100) NULL COMMENT ''H5登录密码(BCrypt)'' AFTER username',
    'SELECT ''supplier.password exists''');
PREPARE stmt FROM @ddl; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 账号不预置（BCrypt 无法在 SQL 可靠生成），上线后经 /m/auth/register 或管理端开通。
-- 自动化测试固定账号 driver1 / supplier1 / driver8 由
-- db/03-基线数据/seed_test_accounts.sql 统一补齐（仅测试环境执行）。
