-- V9__audit_log.sql — F-06 操作审计日志（2026-11-20）
-- AOP 切面拦截全部 @RequirePermission 写端点，记录 操作人/时间/端点/参数摘要/结果码

CREATE TABLE sys_audit_log (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  operator VARCHAR(50) NOT NULL COMMENT '操作人（登录账号名）',
  endpoint VARCHAR(100) NOT NULL COMMENT '请求端点',
  http_method VARCHAR(10) NOT NULL COMMENT 'HTTP 方法',
  params_digest VARCHAR(500) COMMENT '关键参数摘要（JSON 截断）',
  result_code INT NOT NULL COMMENT '业务结果码（200=成功，400/500=失败）',
  create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
  KEY idx_operator (operator),
  KEY idx_time (create_time)
) COMMENT '操作审计日志（F-06）';
