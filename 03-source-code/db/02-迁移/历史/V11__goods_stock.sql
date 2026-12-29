-- V11__goods_stock.sql — G3 库存扣减与商品编辑（2026-11-20）
-- stock 件数库存；存量商品默认 100 保证可下单

ALTER TABLE goods ADD COLUMN stock INT NOT NULL DEFAULT 100 COMMENT '库存件数' AFTER price;
