-- V18: 绑定变更流水表（遗留项批次③，R8 TC-AUDIT-002 归档项落实）
-- 背景：司机/车辆双向绑定变更此前只能从 sys_audit_log 的 params_digest 反推，
-- 无法按司机/车牌直接检索变更历史。本表记录所有绑定变更（绑定/解绑/换绑）。
CREATE TABLE driver_vehicle_log (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    driver_id   BIGINT         NULL COMMENT '司机ID（解绑后可能已不存在，保留历史值）',
    vehicle_plate VARCHAR(20)  NULL COMMENT '车牌号',
    action      VARCHAR(10)    NOT NULL COMMENT 'BIND=绑定 / UNBIND=解绑 / CHANGE=换绑',
    detail      VARCHAR(255)   NULL COMMENT '变更说明（旧值→新值）',
    operator    VARCHAR(50)    NOT NULL DEFAULT 'system' COMMENT '操作人（登录名，统一小写）',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    KEY idx_dvl_driver (driver_id),
    KEY idx_dvl_plate (vehicle_plate),
    KEY idx_dvl_time (create_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='司机-车辆绑定变更流水';
