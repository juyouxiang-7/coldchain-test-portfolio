-- =============================================================
-- V20 补回 4 个名称唯一索引（fresh 建库缺约束 → 并发同名可落多行）
--
-- 背景：2026-12-28 夜间 UI 回归（--fresh 从零建库）失败：
--   test_concurrent_same_name_creates_single_row 8 并发同名建仓，
--   期望仅 1 个成功，实际 6 个返回 200，库中落下 6 条同名仓库。
-- 根因：应用层 WarehouseServiceImpl.checkNameUnique 是「先 SELECT 再 INSERT」，
--       数据库层无唯一索引兜底；开发库（transport_db）早已手工加过这 4 个索引，
--       但 db/01-建表 与 V2~V19 迁移都没有写，fresh 建出来的库缺约束。
-- 对齐：索引名与开发库 SHOW CREATE TABLE 一致。
-- 说明：seed_baseline.sql 已同步清掉「批测仓库001」8 行、「批测路线001」8 行
--       重复残留，本迁移先于种子导入执行，索引建在空表上，种子随后可正常导入。
-- =============================================================

SET NAMES utf8mb4;

ALTER TABLE warehouse        ADD UNIQUE KEY `uk_warehouse_name` (`warehouse_name`);
ALTER TABLE supplier         ADD UNIQUE KEY `uk_supplier_name`  (`supplier_name`);
ALTER TABLE logistics_node   ADD UNIQUE KEY `uk_node_code`      (`node_code`);
ALTER TABLE transport_route  ADD UNIQUE KEY `uk_route_name`     (`route_name`);
