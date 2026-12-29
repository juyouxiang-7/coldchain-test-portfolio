-- V13__supplier_confirm.sql — G8 供应商接单确认（2026-11-20）

ALTER TABLE purchase_order ADD COLUMN supplier_confirm_time DATETIME NULL COMMENT '供应商接单确认时间' AFTER pay_time;
ALTER TABLE purchase_order ADD COLUMN supplier_confirm_by VARCHAR(50) NULL COMMENT '供应商接单确认操作人' AFTER supplier_confirm_time;
