-- V12__message_and_reject.sql — G5 司机消息 + G7 报关驳回（2026-11-20）

-- G5：司机消息（任务变更通知）
CREATE TABLE IF NOT EXISTS driver_message (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  driver_id BIGINT NOT NULL COMMENT '接收司机',
  task_id BIGINT NULL COMMENT '关联运输任务',
  title VARCHAR(100) NOT NULL COMMENT '消息标题',
  content VARCHAR(500) NOT NULL COMMENT '消息内容',
  is_read TINYINT NOT NULL DEFAULT 0 COMMENT '0-未读 1-已读',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_dm_driver (driver_id, is_read)
) COMMENT '司机端任务变更消息';

-- G7：报关驳回原因
ALTER TABLE customs_declaration ADD COLUMN reject_reason VARCHAR(255) NULL COMMENT '驳回原因' AFTER remark;
