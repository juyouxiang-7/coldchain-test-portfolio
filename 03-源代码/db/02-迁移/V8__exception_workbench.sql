-- V8__exception_workbench.sql — F-01 异常处理工作台（2026-11-20）
-- 功能缺口清单 F-01：处理人追溯字段（信息带出 G2：处理人=当前登录人自动填充）

ALTER TABLE transport_exception ADD COLUMN handler VARCHAR(50) NULL COMMENT '处理人（登录账号名）' AFTER handle_result;
