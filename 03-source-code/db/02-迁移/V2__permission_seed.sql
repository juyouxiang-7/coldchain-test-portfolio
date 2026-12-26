-- =====================================================================
-- V2__permission_seed.sql —— 业务写权限种子 + 角色授权（BUG-13 闭环）
-- 执行方式：mysql -uroot transport_db < V2__permission_seed.sql
-- 或在客户端中直接运行本文件。
-- 重要：执行后 dispatcher（物流调度员）才拥有业务写权限；
--       未执行前，除 admin 外所有角色的写操作都会返回 403。
-- 幂等：重复执行不会产生重复数据。
-- =====================================================================

-- 1. 新增业务写权限码（已存在则跳过）
INSERT INTO sys_permission (permission_name, permission_code, parent_id, type, url)
SELECT '业务数据维护', 'biz:write', 0, 2, ''
WHERE NOT EXISTS (SELECT 1 FROM sys_permission WHERE permission_code = 'biz:write');

-- 2. 超级管理员（role_id=1）：补授 biz:write（拦截器对 role 1 本身直通，此处保持数据与行为一致）
INSERT INTO sys_role_permission (role_id, permission_id)
SELECT 1, p.id FROM sys_permission p
WHERE p.permission_code = 'biz:write'
  AND NOT EXISTS (SELECT 1 FROM sys_role_permission rp WHERE rp.role_id = 1 AND rp.permission_id = p.id);

-- 3. 物流调度员（role_id=2）：授予 biz:write，可执行运输/司机/车辆等业务写操作
INSERT INTO sys_role_permission (role_id, permission_id)
SELECT 2, p.id FROM sys_permission p
WHERE p.permission_code = 'biz:write'
  AND NOT EXISTS (SELECT 1 FROM sys_role_permission rp WHERE rp.role_id = 2 AND rp.permission_id = p.id);

-- 只读查看员（role_id=3）不授权：写操作一律 403（产品预期行为）

-- 4. 性能索引（BUG-18 配套，可与本文件一起执行）
ALTER TABLE transport_task ADD INDEX idx_task_status_create (task_status, create_time);
ALTER TABLE transport_task ADD INDEX idx_driver_id (driver_id);
ALTER TABLE transport_task ADD INDEX idx_vehicle_id (vehicle_id);
ALTER TABLE temperature ADD INDEX idx_record_time (record_time);
ALTER TABLE purchase_order ADD INDEX idx_order_time (order_time);
