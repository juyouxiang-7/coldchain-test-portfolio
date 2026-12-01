-- V6__permission_fix.sql — 权限体系调整数据修正（2026-11-19，PRD v1.1 角色收敛决策）
-- 依据：docs/权限体系调整施工图.md 第 4 步 + PRD v1.1（B 端 3 角色 ADMIN/DISPATCHER/VIEWER）
-- 执行前提：角色 4/5（SUPPLIER/RECEIVER）0 权限授权；业务表无 sys_user 外键挂靠（已核实）

-- 1. viewer1 语义纠正：改绑只读查看员（VIEWER）
UPDATE sys_user SET role_id = 3 WHERE username = 'viewer1' AND role_id = 4;

-- 2. 删除命名错配的测试账号（用户名像司机、角色是调度员）
DELETE FROM sys_user WHERE username IN ('driver_zhang', 'driver_wang');

-- 3. 删除批量测试残留账号
DELETE FROM sys_user WHERE username LIKE 'batchuser%';

-- 4. 删除收货方账号（PRD v1.1：RECEIVER 角色废弃，收货视角由 H5 承担）
DELETE FROM sys_user WHERE username = 'warehouse1' AND role_id = 5;

-- 5. 删除废弃角色（先删账号再删角色，sys_user.role_id FK 挂靠已清空）
DELETE FROM sys_role WHERE role_code IN ('SUPPLIER', 'RECEIVER');

-- 预期终态：sys_role 剩 3 行（ADMIN/DISPATCHER/VIEWER）；sys_user 剩 admin + dispatcher1/2 + viewer1 共 4 行
