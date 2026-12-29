-- =============================================================
-- V19 补建历史迁移遗漏的 3 张表
--
-- 背景：V2~V18 全量执行后只有 24 张表，而 seed_baseline.sql 里
--       含 trace_record / transport_route_node / failure_analysis 的数据，
--       直接导入会报 1146 (Table doesn't exist)。
-- 来源：2026-11-28 从生产库 SHOW CREATE TABLE 导出，结构与线上一致。
-- 幂等：全部 IF NOT EXISTS，重复执行不报错。
-- =============================================================

SET NAMES utf8mb4;

-- 溯源记录表：物流时间线（TraceController 读取，UI test_07 依赖）
CREATE TABLE IF NOT EXISTS `trace_record` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '记录ID',
  `order_no` varchar(64) NOT NULL COMMENT '采购订单号',
  `task_no` varchar(64) DEFAULT NULL COMMENT '运输任务号',
  `node_name` varchar(100) NOT NULL COMMENT '节点名称',
  `node_type` varchar(32) NOT NULL COMMENT '节点类型：订单创建/出库/口岸通关/中转/签收',
  `record_time` datetime NOT NULL COMMENT '节点发生时间',
  `operator` varchar(50) DEFAULT NULL COMMENT '操作人',
  `temp_status` varchar(20) DEFAULT NULL COMMENT '温度状态：正常/异常',
  `remark` varchar(255) DEFAULT NULL COMMENT '备注',
  `is_uploaded` tinyint DEFAULT '0' COMMENT '是否已上链：0-否，1-是',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_order_no` (`order_no`),
  KEY `idx_task_no` (`task_no`),
  KEY `idx_record_time` (`record_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='溯源记录表';

-- 路线-节点关联表：路线编排（外键依赖 transport_route、logistics_node，二者由基础 schema 建）
CREATE TABLE IF NOT EXISTS `transport_route_node` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '关联ID',
  `route_id` bigint NOT NULL COMMENT '路线ID',
  `node_id` bigint NOT NULL COMMENT '节点ID',
  `node_order` int DEFAULT '0' COMMENT '节点顺序（1开始）',
  `stay_duration` int DEFAULT '0' COMMENT '预计停留时长（分钟）',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_route_node` (`route_id`,`node_id`),
  KEY `node_id` (`node_id`),
  CONSTRAINT `transport_route_node_ibfk_1` FOREIGN KEY (`route_id`) REFERENCES `transport_route` (`id`),
  CONSTRAINT `transport_route_node_ibfk_2` FOREIGN KEY (`node_id`) REFERENCES `logistics_node` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='路线-节点关联表';

-- AI 失败分析结果表：UI 自动化 ai_analyzer.py 的落库表，不影响业务运行
CREATE TABLE IF NOT EXISTS `failure_analysis` (
  `id` int NOT NULL AUTO_INCREMENT,
  `test_name` varchar(255) NOT NULL,
  `summary` varchar(500) DEFAULT NULL,
  `root_cause` text,
  `troubleshooting` text,
  `fix_suggestion` text,
  `confidence` varchar(20) DEFAULT NULL,
  `confidence_reason` varchar(500) DEFAULT NULL,
  `raw_log` text,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_test_name` (`test_name`),
  KEY `idx_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
