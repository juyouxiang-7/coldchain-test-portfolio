-- V14__transport_notice.sql — F-02 温控越界告警通知（2026-11-20）

CREATE TABLE IF NOT EXISTS transport_notice (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  exception_id BIGINT NOT NULL COMMENT '关联异常单',
  task_id BIGINT NULL COMMENT '关联运输任务',
  title VARCHAR(100) NOT NULL COMMENT '通知标题',
  content VARCHAR(500) NOT NULL COMMENT '通知内容（含任务号与超温值）',
  is_read TINYINT NOT NULL DEFAULT 0 COMMENT '0-未读 1-已读',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_tn_read (is_read)
) COMMENT='温控越界告警通知';
