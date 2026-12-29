-- V10__list_indexes.sql — F3 列表接口按归属查询配套索引（2026-11-20）
-- transport_task.driver_id 索引 V2 已建（idx_driver_id），此处补齐供应商两表

ALTER TABLE goods ADD INDEX idx_goods_supplier (supplier_id);
ALTER TABLE purchase_order ADD INDEX idx_po_supplier (supplier_id);
