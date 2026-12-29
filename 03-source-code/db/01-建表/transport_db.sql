-- =============================================
-- 全链路温控系统 - 数据库结构基线（27 张表，纯结构 DDL，无任何业务数据）
--
-- 来源：2026-12-29 从零建库（旧 01-建表 + V2~V20 迁移脚本）得到最终结构后，
--       用 mysqldump --no-data 固化，包含全部表、列、索引、约束（含 uk_warehouse_name /
--       uk_supplier_name / uk_node_code / uk_route_name / uq_temp_report 等唯一索引）。
-- 规则：
--   1) 本文件 = 基线的最终结构，**不再修改**；后续任何结构变更（加表/列/索引/约束）
--      一律新增 db/02-迁移/V21__xxx.sql 增量文件，由 CI `--fresh` 按编号顺序执行。
--   2) V2~V20 历史迁移已归档到 db/02-迁移/历史/，不参与新库构建（其效果已包含在本文件）。
--   3) 业务数据一律在 db/03-基线数据/seed_baseline.sql，本文件不含 INSERT。
-- =============================================


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

-- 目标库：CI/流水线会用 sed 把这一行替换成各自的隔离库名（transport_ci 等）
USE transport_db;

DROP TABLE IF EXISTS `customer`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `customer` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '客户ID',
  `username` varchar(50) NOT NULL COMMENT '用户名',
  `password` varchar(100) NOT NULL COMMENT '密码(BCrypt)',
  `nickname` varchar(50) DEFAULT NULL COMMENT '昵称',
  `phone` varchar(20) DEFAULT NULL COMMENT '手机号',
  `email` varchar(100) DEFAULT NULL COMMENT '邮箱',
  `status` tinyint DEFAULT '1' COMMENT '状态：0-禁用，1-正常',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `username` (`username`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='C端客户表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `customs_declaration`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `customs_declaration` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '报关ID',
  `order_no` varchar(64) NOT NULL COMMENT '采购单号',
  `declaration_no` varchar(64) NOT NULL COMMENT '报关单号',
  `cargo_name` varchar(100) DEFAULT NULL COMMENT '货物名称',
  `origin` varchar(50) DEFAULT NULL COMMENT '产地',
  `weight` decimal(12,2) DEFAULT NULL COMMENT '重量(kg)',
  `value` decimal(12,2) DEFAULT NULL COMMENT '货值',
  `port` varchar(50) DEFAULT NULL COMMENT '口岸',
  `customs_status` tinyint DEFAULT '0' COMMENT '通关状态：0-待申报，1-申报中，2-查验中，3-已放行',
  `declare_time` datetime DEFAULT NULL COMMENT '申报时间',
  `remark` varchar(255) DEFAULT NULL COMMENT '备注',
  `reject_reason` varchar(255) DEFAULT NULL COMMENT '驳回原因',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_declaration_no` (`declaration_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='通关记录表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `driver`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `driver` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '司机ID',
  `driver_name` varchar(50) NOT NULL COMMENT '司机姓名',
  `phone` varchar(30) NOT NULL COMMENT '联系电话',
  `license_no` varchar(64) NOT NULL COMMENT '驾驶证号',
  `license_type` varchar(10) DEFAULT NULL COMMENT '驾照类型：A1/A2/B1/B2/C1',
  `age` int DEFAULT NULL COMMENT '年龄',
  `driving_years` int DEFAULT NULL COMMENT '驾龄(年)',
  `vehicle_plate` varchar(32) DEFAULT NULL COMMENT '绑定车辆车牌号',
  `monthly_tasks` int DEFAULT '0' COMMENT '本月任务数',
  `status` varchar(20) DEFAULT 'active' COMMENT '状态：active-在职/rest-休息/leave-休假/off-离职',
  `username` varchar(50) DEFAULT NULL COMMENT 'H5登录用户名',
  `password` varchar(100) DEFAULT NULL COMMENT 'H5登录密码(BCrypt)',
  `account_status` tinyint DEFAULT '0' COMMENT 'H5账号状态：0-未开通，1-正常，2-禁用',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `nationality` varchar(20) DEFAULT '中国',
  PRIMARY KEY (`id`),
  UNIQUE KEY `license_no` (`license_no`),
  KEY `idx_license_no` (`license_no`),
  KEY `idx_vehicle_plate` (`vehicle_plate`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='司机表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `driver_message`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `driver_message` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `driver_id` bigint NOT NULL COMMENT '接收司机',
  `task_id` bigint DEFAULT NULL COMMENT '关联运输任务',
  `title` varchar(100) COLLATE utf8mb4_general_ci NOT NULL COMMENT '消息标题',
  `content` varchar(500) COLLATE utf8mb4_general_ci NOT NULL COMMENT '消息内容',
  `is_read` tinyint NOT NULL DEFAULT '0' COMMENT '0-未读 1-已读',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_dm_driver` (`driver_id`,`is_read`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='司机端任务变更消息';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `driver_vehicle_log`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `driver_vehicle_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `driver_id` bigint DEFAULT NULL COMMENT '司机ID（解绑后可能已不存在，保留历史值）',
  `vehicle_plate` varchar(20) DEFAULT NULL COMMENT '车牌号',
  `action` varchar(10) NOT NULL COMMENT 'BIND=绑定 / UNBIND=解绑 / CHANGE=换绑',
  `detail` varchar(255) DEFAULT NULL COMMENT '变更说明（旧值→新值）',
  `operator` varchar(50) NOT NULL DEFAULT 'system' COMMENT '操作人（登录名，统一小写）',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_dvl_driver` (`driver_id`),
  KEY `idx_dvl_plate` (`vehicle_plate`),
  KEY `idx_dvl_time` (`create_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='司机-车辆绑定变更流水';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `failure_analysis`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `failure_analysis` (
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
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `goods`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `goods` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '商品ID',
  `goods_no` varchar(64) NOT NULL COMMENT '商品编号',
  `goods_name` varchar(100) NOT NULL COMMENT '商品名称（如：金枕头榴莲）',
  `goods_category` varchar(32) NOT NULL COMMENT '商品分类：水果/蔬菜/水产',
  `supplier_id` bigint NOT NULL COMMENT '供应商ID',
  `standard_temp` decimal(5,1) NOT NULL COMMENT '标准储存温度(°C)',
  `standard_humidity` int DEFAULT NULL COMMENT '标准湿度(%)',
  `shelf_life` int DEFAULT NULL COMMENT '保质期(天)',
  `unit` varchar(16) DEFAULT NULL COMMENT '单位：kg/箱/件',
  `price` decimal(10,2) DEFAULT NULL COMMENT '参考单价',
  `stock` int NOT NULL DEFAULT '100' COMMENT '库存件数',
  `status` tinyint DEFAULT '1' COMMENT '状态：0-下架，1-上架',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted` tinyint NOT NULL DEFAULT '0' COMMENT '0-在用 1-已删除',
  PRIMARY KEY (`id`),
  UNIQUE KEY `goods_no` (`goods_no`),
  KEY `idx_goods_supplier` (`supplier_id`),
  CONSTRAINT `goods_ibfk_1` FOREIGN KEY (`supplier_id`) REFERENCES `supplier` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='货物表（水果品类）';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `logistics_node`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `logistics_node` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '节点ID',
  `node_code` varchar(50) NOT NULL COMMENT '节点编码',
  `node_name` varchar(100) NOT NULL COMMENT '节点名称（如：磨憨口岸、曼谷冷链中心）',
  `node_type` varchar(50) DEFAULT NULL COMMENT '节点类型：warehouse-仓库/customs-口岸/transit-中转/delivery-交付',
  `location` varchar(200) DEFAULT NULL COMMENT '位置描述',
  `contact_person` varchar(50) DEFAULT NULL COMMENT '联系人',
  `contact_phone` varchar(30) DEFAULT NULL COMMENT '联系电话',
  `sort_order` int DEFAULT '0' COMMENT '排序号',
  `remark` varchar(500) DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_node_code` (`node_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='物流节点表（口岸/中转站）';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `purchase_order`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `purchase_order` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '采购单ID',
  `order_no` varchar(64) NOT NULL COMMENT '采购单号',
  `supplier_id` bigint NOT NULL COMMENT '供应商ID',
  `warehouse_id` bigint NOT NULL COMMENT '入库仓库ID',
  `total_amount` decimal(12,2) DEFAULT NULL COMMENT '订单总金额',
  `currency` varchar(10) DEFAULT 'CNY' COMMENT '币种：CNY-人民币/USD-美元/THB-泰铢/VND-越南盾',
  `order_status` int DEFAULT '0' COMMENT '状态：0-待确认，1-已确认，2-运输中，3-已签收，4-已取消',
  `order_time` datetime NOT NULL COMMENT '下单时间',
  `remark` varchar(255) DEFAULT NULL COMMENT '备注',
  `customer_id` bigint DEFAULT NULL COMMENT 'C端客户ID',
  `payment_status` tinyint DEFAULT '0' COMMENT '结算状态：0-未支付，1-已支付，2-已退款',
  `pay_time` datetime DEFAULT NULL COMMENT '支付时间',
  `supplier_confirm_time` datetime DEFAULT NULL COMMENT '供应商接单确认时间',
  `supplier_confirm_by` varchar(50) DEFAULT NULL COMMENT '供应商接单确认操作人',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `order_no` (`order_no`),
  KEY `warehouse_id` (`warehouse_id`),
  KEY `idx_order_time` (`order_time`),
  KEY `idx_po_supplier` (`supplier_id`),
  CONSTRAINT `purchase_order_ibfk_1` FOREIGN KEY (`supplier_id`) REFERENCES `supplier` (`id`),
  CONSTRAINT `purchase_order_ibfk_2` FOREIGN KEY (`warehouse_id`) REFERENCES `warehouse` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='采购订单表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `purchase_order_item`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `purchase_order_item` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '明细ID',
  `order_no` varchar(64) NOT NULL COMMENT '关联采购单号',
  `goods_id` bigint NOT NULL COMMENT '商品ID',
  `goods_num` decimal(10,2) NOT NULL COMMENT '采购数量',
  `unit_price` decimal(10,2) NOT NULL COMMENT '单价',
  `subtotal` decimal(12,2) NOT NULL COMMENT '小计金额',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `goods_id` (`goods_id`),
  CONSTRAINT `purchase_order_item_ibfk_1` FOREIGN KEY (`goods_id`) REFERENCES `goods` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='采购订单明细表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `supplier`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `supplier` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '供应商ID',
  `supplier_name` varchar(100) NOT NULL COMMENT '供应商名称',
  `contact_person` varchar(50) NOT NULL COMMENT '联系人',
  `phone` varchar(30) NOT NULL COMMENT '联系电话',
  `address` varchar(255) DEFAULT NULL COMMENT '地址（如：泰国尖竹汶府/越南岘港）',
  `business_scope` varchar(255) DEFAULT NULL COMMENT '经营范围（如：榴莲、山竹、火龙果）',
  `status` tinyint DEFAULT '1' COMMENT '状态：0-停用，1-正常',
  `username` varchar(50) DEFAULT NULL COMMENT 'H5登录用户名',
  `password` varchar(100) DEFAULT NULL COMMENT 'H5登录密码(BCrypt)',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted` tinyint NOT NULL DEFAULT '0' COMMENT '0-在用 1-已删除',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_supplier_name` (`supplier_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='供应商表（东南亚水果种植商）';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `sys_audit_log`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sys_audit_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `operator` varchar(50) COLLATE utf8mb4_general_ci NOT NULL COMMENT '操作人（登录账号名）',
  `endpoint` varchar(100) COLLATE utf8mb4_general_ci NOT NULL COMMENT '请求端点',
  `http_method` varchar(10) COLLATE utf8mb4_general_ci NOT NULL COMMENT 'HTTP 方法',
  `params_digest` varchar(500) COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT '关键参数摘要（JSON 截断）',
  `result_code` int NOT NULL COMMENT '业务结果码（200=成功，400/500=失败）',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_operator` (`operator`),
  KEY `idx_time` (`create_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='操作审计日志（F-06）';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `sys_permission`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sys_permission` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '权限ID',
  `permission_name` varchar(50) NOT NULL COMMENT '权限名称',
  `permission_code` varchar(100) NOT NULL COMMENT '权限编码',
  `parent_id` bigint DEFAULT '0' COMMENT '父权限ID（0表示顶级）',
  `type` tinyint NOT NULL COMMENT '类型：1-菜单，2-按钮，3-接口',
  `url` varchar(200) DEFAULT NULL COMMENT '资源URL/路径',
  `sort_order` int DEFAULT '0' COMMENT '排序号',
  `icon` varchar(50) DEFAULT NULL COMMENT '图标',
  `status` tinyint DEFAULT '1' COMMENT '状态：0-禁用，1-启用',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `permission_code` (`permission_code`),
  KEY `idx_parent_id` (`parent_id`),
  KEY `idx_permission_code` (`permission_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='系统权限表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `sys_role`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sys_role` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '角色ID',
  `role_name` varchar(50) NOT NULL COMMENT '角色名称',
  `role_code` varchar(50) NOT NULL COMMENT '角色编码',
  `remark` varchar(200) DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `role_code` (`role_code`),
  KEY `idx_role_code` (`role_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='系统角色表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `sys_role_permission`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sys_role_permission` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '关联ID',
  `role_id` bigint NOT NULL COMMENT '角色ID',
  `permission_id` bigint NOT NULL COMMENT '权限ID',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_role_permission` (`role_id`,`permission_id`),
  KEY `idx_role_id` (`role_id`),
  KEY `idx_permission_id` (`permission_id`),
  CONSTRAINT `fk_rp_permission` FOREIGN KEY (`permission_id`) REFERENCES `sys_permission` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_rp_role` FOREIGN KEY (`role_id`) REFERENCES `sys_role` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='角色-权限关联表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `sys_user`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sys_user` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '用户ID',
  `username` varchar(50) NOT NULL COMMENT '用户名',
  `password` varchar(100) NOT NULL COMMENT '密码（加密后）',
  `real_name` varchar(50) DEFAULT NULL COMMENT '真实姓名',
  `phone` varchar(20) DEFAULT NULL COMMENT '手机号',
  `email` varchar(100) DEFAULT NULL COMMENT '邮箱',
  `role_id` bigint DEFAULT NULL COMMENT '角色ID',
  `status` tinyint DEFAULT '1' COMMENT '状态：0-禁用，1-启用',
  `salt` varchar(50) DEFAULT NULL COMMENT '密码盐值',
  `last_login_time` datetime DEFAULT NULL COMMENT '最后登录时间',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `username` (`username`),
  KEY `idx_username` (`username`),
  KEY `idx_role_id` (`role_id`),
  CONSTRAINT `sys_user_ibfk_1` FOREIGN KEY (`role_id`) REFERENCES `sys_role` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='系统用户表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `sys_user_permission`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `sys_user_permission` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '关联ID',
  `user_id` bigint NOT NULL COMMENT '用户ID',
  `permission_code` varchar(100) NOT NULL COMMENT '权限编码',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_permission` (`user_id`,`permission_code`),
  KEY `idx_user_id` (`user_id`),
  CONSTRAINT `sys_user_permission_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `sys_user` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='用户-权限关联表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `temperature`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `temperature` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '温度记录ID',
  `task_id` varchar(64) DEFAULT NULL COMMENT '任务编号（关联transport_task.task_no）',
  `vehicle_plate` varchar(32) DEFAULT NULL COMMENT '车牌号',
  `current_temp` decimal(5,2) DEFAULT NULL COMMENT '当前温度(°C)',
  `current_humidity` decimal(5,1) DEFAULT NULL COMMENT '当前湿度(%)',
  `min_temp` decimal(5,2) DEFAULT NULL COMMENT '温控下限(°C)',
  `max_temp` decimal(5,2) DEFAULT NULL COMMENT '温控上限(°C)',
  `status` int DEFAULT '1' COMMENT '状态：0-异常，1-正常',
  `record_time` datetime DEFAULT NULL COMMENT '记录时间',
  `location` varchar(200) DEFAULT NULL COMMENT '监测位置（对应logistics_node.node_name）',
  `remark` varchar(500) DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_temp_report` (`task_id`,`vehicle_plate`,`record_time`),
  KEY `idx_task_id` (`task_id`),
  KEY `idx_vehicle_plate` (`vehicle_plate`),
  KEY `idx_status` (`status`),
  KEY `idx_record_time` (`record_time`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='温度监控表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `trace_record`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `trace_record` (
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
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `transport_exception`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transport_exception` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '异常ID',
  `task_id` bigint NOT NULL COMMENT '运输任务ID',
  `exception_type` varchar(32) NOT NULL COMMENT '异常类型：温度异常/车辆故障/延时/通关异常',
  `exception_desc` varchar(512) NOT NULL COMMENT '异常描述',
  `handle_status` int DEFAULT '0' COMMENT '处理状态：0-未处理，1-处理中，2-已处理',
  `handle_result` varchar(512) DEFAULT NULL COMMENT '处理结果',
  `handler` varchar(50) DEFAULT NULL COMMENT '处理人（登录账号名）',
  `exception_time` datetime NOT NULL COMMENT '异常发生时间',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `task_id` (`task_id`),
  CONSTRAINT `transport_exception_ibfk_1` FOREIGN KEY (`task_id`) REFERENCES `transport_task` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='运输异常记录表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `transport_monitor`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transport_monitor` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '监控ID',
  `task_id` bigint NOT NULL COMMENT '运输任务ID',
  `vehicle_id` bigint NOT NULL COMMENT '车辆ID',
  `record_time` datetime NOT NULL COMMENT '采集时间',
  `current_temp` decimal(5,1) NOT NULL COMMENT '车厢实时温度(°C)',
  `current_humidity` int DEFAULT NULL COMMENT '实时湿度(%)',
  `location` varchar(255) DEFAULT NULL COMMENT '当前位置',
  `speed` decimal(5,1) DEFAULT NULL COMMENT '车速(km/h)',
  `temp_status` int DEFAULT '0' COMMENT '温度状态：0-正常，1-偏高，2-偏低',
  `device_no` varchar(64) DEFAULT NULL COMMENT '物联网设备编号',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='运输实时监控表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `transport_notice`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transport_notice` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `exception_id` bigint NOT NULL COMMENT '关联异常单',
  `task_id` bigint DEFAULT NULL COMMENT '关联运输任务',
  `title` varchar(100) COLLATE utf8mb4_general_ci NOT NULL COMMENT '通知标题',
  `content` varchar(500) COLLATE utf8mb4_general_ci NOT NULL COMMENT '通知内容（含任务号与超温值）',
  `is_read` tinyint NOT NULL DEFAULT '0' COMMENT '0-未读 1-已读',
  `create_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_tn_read` (`is_read`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='温控越界告警通知';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `transport_route`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transport_route` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '路线ID',
  `route_name` varchar(100) NOT NULL COMMENT '路线名称（如：曼谷→磨憨→昆明）',
  `start_warehouse_id` bigint DEFAULT NULL COMMENT '起点仓库ID',
  `end_warehouse_id` bigint DEFAULT NULL COMMENT '终点仓库ID',
  `start_point` varchar(100) DEFAULT NULL COMMENT '起点名称（如：曼谷冷链中心）',
  `end_point` varchar(100) DEFAULT NULL COMMENT '终点名称（如：昆明销地仓）',
  `waypoints` varchar(500) DEFAULT NULL COMMENT '途经节点ID，逗号分隔（如：1,2,3）对应logistics_node.id',
  `route_distance` decimal(10,2) DEFAULT NULL COMMENT '里程(公里)',
  `expected_duration` int DEFAULT NULL COMMENT '预计耗时(小时)',
  `route_status` int DEFAULT '1' COMMENT '状态：0-停用，1-启用',
  `remark` varchar(255) DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_route_name` (`route_name`),
  KEY `start_warehouse_id` (`start_warehouse_id`),
  KEY `end_warehouse_id` (`end_warehouse_id`),
  CONSTRAINT `transport_route_ibfk_1` FOREIGN KEY (`start_warehouse_id`) REFERENCES `warehouse` (`id`),
  CONSTRAINT `transport_route_ibfk_2` FOREIGN KEY (`end_warehouse_id`) REFERENCES `warehouse` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='运输路线表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `transport_route_node`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transport_route_node` (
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
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `transport_task`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `transport_task` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '任务ID',
  `task_no` varchar(64) NOT NULL COMMENT '任务编号',
  `route_id` bigint NOT NULL COMMENT '路线ID',
  `vehicle_id` bigint NOT NULL COMMENT '车辆ID',
  `driver_id` bigint NOT NULL COMMENT '司机ID',
  `customs_driver_id` bigint DEFAULT NULL COMMENT '入境后中国司机ID',
  `customs_vehicle_id` bigint DEFAULT NULL COMMENT '中国境内车辆ID',
  `order_no` varchar(64) DEFAULT NULL COMMENT '关联采购单号',
  `cargo_type` varchar(100) NOT NULL COMMENT '货物类型（如：金枕头榴莲）',
  `require_temp` decimal(5,1) NOT NULL COMMENT '要求运输温度(°C)',
  `plan_start_time` datetime NOT NULL COMMENT '计划出发时间',
  `plan_end_time` datetime NOT NULL COMMENT '计划到达时间',
  `actual_start_time` datetime DEFAULT NULL COMMENT '实际出发时间',
  `actual_end_time` datetime DEFAULT NULL COMMENT '实际到达时间',
  `task_status` int DEFAULT '0' COMMENT '状态：0-待出发，1-运输中，2-已完成，3-已取消',
  `remark` varchar(512) DEFAULT NULL COMMENT '备注',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `deleted` tinyint NOT NULL DEFAULT '0' COMMENT '0-在用 1-已删除',
  PRIMARY KEY (`id`),
  UNIQUE KEY `task_no` (`task_no`),
  KEY `route_id` (`route_id`),
  KEY `customs_driver_id` (`customs_driver_id`),
  KEY `customs_vehicle_id` (`customs_vehicle_id`),
  KEY `idx_task_status_create` (`task_status`,`create_time`),
  KEY `idx_driver_id` (`driver_id`),
  KEY `idx_vehicle_id` (`vehicle_id`),
  CONSTRAINT `transport_task_ibfk_1` FOREIGN KEY (`route_id`) REFERENCES `transport_route` (`id`),
  CONSTRAINT `transport_task_ibfk_2` FOREIGN KEY (`vehicle_id`) REFERENCES `vehicle` (`id`),
  CONSTRAINT `transport_task_ibfk_3` FOREIGN KEY (`driver_id`) REFERENCES `driver` (`id`),
  CONSTRAINT `transport_task_ibfk_4` FOREIGN KEY (`customs_driver_id`) REFERENCES `driver` (`id`),
  CONSTRAINT `transport_task_ibfk_5` FOREIGN KEY (`customs_vehicle_id`) REFERENCES `vehicle` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='运输任务表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `vehicle`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `vehicle` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '车辆ID',
  `plate_no` varchar(32) NOT NULL COMMENT '车牌号',
  `vehicle_type` varchar(32) NOT NULL COMMENT '车辆类型：冷链车/冷藏车/冷冻车',
  `max_load` decimal(10,2) DEFAULT NULL COMMENT '最大载重(吨)',
  `temp_min` decimal(5,1) DEFAULT NULL COMMENT '温控下限(°C)',
  `temp_max` decimal(5,1) DEFAULT NULL COMMENT '温控上限(°C)',
  `driver_id` bigint DEFAULT NULL COMMENT '绑定司机ID',
  `vehicle_status` int DEFAULT '0' COMMENT '状态：0-闲置，1-运行中，2-维修中',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `plate_no` (`plate_no`),
  KEY `driver_id` (`driver_id`),
  CONSTRAINT `vehicle_ibfk_1` FOREIGN KEY (`driver_id`) REFERENCES `driver` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='车辆表';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `warehouse`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `warehouse` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT '仓库ID',
  `warehouse_name` varchar(100) NOT NULL COMMENT '仓库名称',
  `warehouse_type` varchar(32) DEFAULT NULL COMMENT '仓库类型：口岸仓/销地仓/中转仓',
  `address` varchar(255) NOT NULL COMMENT '仓库地址',
  `manager_name` varchar(50) DEFAULT NULL COMMENT '仓库管理员',
  `manager_phone` varchar(30) DEFAULT NULL COMMENT '管理员电话',
  `min_temp` decimal(5,1) DEFAULT NULL COMMENT '最低储存温度(°C)',
  `max_temp` decimal(5,1) DEFAULT NULL COMMENT '最高储存温度(°C)',
  `status` tinyint DEFAULT '1' COMMENT '状态：0-停用，1-正常',
  `create_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `update_time` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_warehouse_name` (`warehouse_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='仓库表（口岸仓/销地仓）';
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

