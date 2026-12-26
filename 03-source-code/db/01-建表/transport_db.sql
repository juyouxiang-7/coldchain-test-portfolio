-- =============================================
-- 全链路温控系统 - 完整数据库脚本
-- 背景：东南亚→中国跨境水果冷链运输
-- 本次调整：仅更新测试数据为东南亚陆运水果场景
--
-- 【演示账号】仅演示环境使用，禁止用于生产/客户环境。
--   admin / dispatcher1 / viewer1 / warehouse1 / driver_zhang / driver_wang
--   口令统一 admin123（BCrypt cost=10，明文说明见 03-基线数据/seed_baseline.sql 文件头）
-- =============================================

-- 1. 先禁用外键检查
SET FOREIGN_KEY_CHECKS = 0;

-- 2. 删除所有表
DROP TABLE IF EXISTS transport_exception;
DROP TABLE IF EXISTS transport_monitor;
DROP TABLE IF EXISTS temperature;
DROP TABLE IF EXISTS transport_task;
DROP TABLE IF EXISTS vehicle;
DROP TABLE IF EXISTS driver;
DROP TABLE IF EXISTS logistics_node;
DROP TABLE IF EXISTS transport_route;
DROP TABLE IF EXISTS purchase_order_item;
DROP TABLE IF EXISTS purchase_order;
DROP TABLE IF EXISTS goods;
DROP TABLE IF EXISTS warehouse;
DROP TABLE IF EXISTS supplier;
DROP TABLE IF EXISTS customs_declaration;
DROP TABLE IF EXISTS sys_user_permission;
DROP TABLE IF EXISTS sys_role_permission;
DROP TABLE IF EXISTS sys_permission;
DROP TABLE IF EXISTS sys_user;
DROP TABLE IF EXISTS sys_role;

-- 3. 恢复外键检查
SET FOREIGN_KEY_CHECKS = 1;

USE transport_db;

-- =============================================
-- 基础管理模块
-- =============================================

-- 系统角色表
CREATE TABLE sys_role (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '角色ID',
    role_name VARCHAR(50) NOT NULL COMMENT '角色名称',
    role_code VARCHAR(50) NOT NULL UNIQUE COMMENT '角色编码',
    remark VARCHAR(200) COMMENT '备注',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_role_code (role_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统角色表';

-- 系统用户表
CREATE TABLE sys_user (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '用户ID',
    username VARCHAR(50) NOT NULL UNIQUE COMMENT '用户名',
    password VARCHAR(100) NOT NULL COMMENT '密码（加密后）',
    real_name VARCHAR(50) COMMENT '真实姓名',
    phone VARCHAR(20) COMMENT '手机号',
    email VARCHAR(100) COMMENT '邮箱',
    role_id BIGINT COMMENT '角色ID',
    status TINYINT DEFAULT 1 COMMENT '状态：0-禁用，1-启用',
    salt VARCHAR(50) COMMENT '密码盐值',
    last_login_time DATETIME COMMENT '最后登录时间',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_username (username),
    INDEX idx_role_id (role_id),
    FOREIGN KEY (role_id) REFERENCES sys_role(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统用户表';

-- 系统权限表
CREATE TABLE sys_permission (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '权限ID',
    permission_name VARCHAR(50) NOT NULL COMMENT '权限名称',
    permission_code VARCHAR(100) NOT NULL UNIQUE COMMENT '权限编码',
    parent_id BIGINT DEFAULT 0 COMMENT '父权限ID（0表示顶级）',
    type TINYINT NOT NULL COMMENT '类型：1-菜单，2-按钮，3-接口',
    url VARCHAR(200) COMMENT '资源URL/路径',
    sort_order INT DEFAULT 0 COMMENT '排序号',
    icon VARCHAR(50) COMMENT '图标',
    status TINYINT DEFAULT 1 COMMENT '状态：0-禁用，1-启用',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_parent_id (parent_id),
    INDEX idx_permission_code (permission_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统权限表';

-- 角色-权限关联表
CREATE TABLE sys_role_permission (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '关联ID',
    role_id BIGINT NOT NULL COMMENT '角色ID',
    permission_id BIGINT NOT NULL COMMENT '权限ID',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_role_permission (role_id, permission_id),
    INDEX idx_role_id (role_id),
    INDEX idx_permission_id (permission_id),
    CONSTRAINT fk_rp_role FOREIGN KEY (role_id) REFERENCES sys_role(id) ON DELETE CASCADE,
    CONSTRAINT fk_rp_permission FOREIGN KEY (permission_id) REFERENCES sys_permission(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='角色-权限关联表';

-- 用户-权限关联表
CREATE TABLE sys_user_permission (
                                     id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '关联ID',
                                     user_id BIGINT NOT NULL COMMENT '用户ID',
                                     permission_code VARCHAR(100) NOT NULL COMMENT '权限编码',
                                     create_time DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
                                     UNIQUE KEY uk_user_permission (user_id, permission_code),
                                     INDEX idx_user_id (user_id),
                                     FOREIGN KEY (user_id) REFERENCES sys_user(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户-权限关联表';

-- =============================================
-- 资源管理模块
-- =============================================

-- 供应商表（东南亚水果种植商/供应商）
CREATE TABLE supplier (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '供应商ID',
    supplier_name VARCHAR(100) NOT NULL COMMENT '供应商名称',
    contact_person VARCHAR(50) NOT NULL COMMENT '联系人',
    phone VARCHAR(30) NOT NULL COMMENT '联系电话',
    address VARCHAR(255) COMMENT '地址（如：泰国尖竹汶府/越南岘港）',
    business_scope VARCHAR(255) COMMENT '经营范围（如：榴莲、山竹、火龙果）',
    status TINYINT DEFAULT 1 COMMENT '状态：0-停用，1-正常',
    username VARCHAR(50) COMMENT 'H5登录用户名',
    password VARCHAR(100) COMMENT 'H5登录密码(BCrypt)',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='供应商表（东南亚水果种植商）';

-- 仓库表（口岸仓、销地仓）
CREATE TABLE warehouse (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '仓库ID',
    warehouse_name VARCHAR(100) NOT NULL COMMENT '仓库名称',
    warehouse_type VARCHAR(32) COMMENT '仓库类型：口岸仓/销地仓/中转仓',
    address VARCHAR(255) NOT NULL COMMENT '仓库地址',
    manager_name VARCHAR(50) COMMENT '仓库管理员',
    manager_phone VARCHAR(30) COMMENT '管理员电话',
    min_temp DECIMAL(5,1) COMMENT '最低储存温度(°C)',
    max_temp DECIMAL(5,1) COMMENT '最高储存温度(°C)',
    status TINYINT DEFAULT 1 COMMENT '状态：0-停用，1-正常',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='仓库表（口岸仓/销地仓）';

-- 货物表（水果品类）
CREATE TABLE goods (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '商品ID',
    goods_no VARCHAR(64) NOT NULL UNIQUE COMMENT '商品编号',
    goods_name VARCHAR(100) NOT NULL COMMENT '商品名称（如：金枕头榴莲）',
    goods_category VARCHAR(32) NOT NULL COMMENT '商品分类：水果/蔬菜/水产',
    supplier_id BIGINT NOT NULL COMMENT '供应商ID',
    standard_temp DECIMAL(5,1) NOT NULL COMMENT '标准储存温度(°C)',
    standard_humidity INT COMMENT '标准湿度(%)',
    shelf_life INT COMMENT '保质期(天)',
    unit VARCHAR(16) COMMENT '单位：kg/箱/件',
    price DECIMAL(10,2) COMMENT '参考单价',
    status TINYINT DEFAULT 1 COMMENT '状态：0-下架，1-上架',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES supplier(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='货物表（水果品类）';

-- 司机表
CREATE TABLE driver (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '司机ID',
    driver_name VARCHAR(50) NOT NULL COMMENT '司机姓名',
    phone VARCHAR(30) NOT NULL COMMENT '联系电话',
    license_no VARCHAR(64) NOT NULL UNIQUE COMMENT '驾驶证号',
    license_type VARCHAR(10) COMMENT '驾照类型：A1/A2/B1/B2/C1',
    age INT COMMENT '年龄',
    driving_years INT COMMENT '驾龄(年)',
    vehicle_plate VARCHAR(32) COMMENT '绑定车辆车牌号',
    monthly_tasks INT DEFAULT 0 COMMENT '本月任务数',
    status VARCHAR(20) DEFAULT 'active' COMMENT '状态：active-在职/rest-休息/leave-休假/off-离职',
    username VARCHAR(50) COMMENT 'H5登录用户名',
    password VARCHAR(100) COMMENT 'H5登录密码(BCrypt)',
    account_status TINYINT DEFAULT 0 COMMENT 'H5账号状态：0-未开通，1-正常，2-禁用',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_license_no (license_no),
    INDEX idx_vehicle_plate (vehicle_plate)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='司机表';

-- 车辆表
CREATE TABLE vehicle (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '车辆ID',
    plate_no VARCHAR(32) NOT NULL UNIQUE COMMENT '车牌号',
    vehicle_type VARCHAR(32) NOT NULL COMMENT '车辆类型：冷链车/冷藏车/冷冻车',
    max_load DECIMAL(10,2) COMMENT '最大载重(吨)',
    temp_min DECIMAL(5,1) COMMENT '温控下限(°C)',
    temp_max DECIMAL(5,1) COMMENT '温控上限(°C)',
    driver_id BIGINT COMMENT '绑定司机ID',
    vehicle_status INT DEFAULT 0 COMMENT '状态：0-闲置，1-运行中，2-维修中',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (driver_id) REFERENCES driver(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='车辆表';

-- 物流节点表（口岸、中转站、监测点）
CREATE TABLE logistics_node (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '节点ID',
    node_code VARCHAR(50) NOT NULL COMMENT '节点编码',
    node_name VARCHAR(100) NOT NULL COMMENT '节点名称（如：磨憨口岸、曼谷冷链中心）',
    node_type VARCHAR(50) COMMENT '节点类型：warehouse-仓库/customs-口岸/transit-中转/delivery-交付',
    location VARCHAR(200) COMMENT '位置描述',
    contact_person VARCHAR(50) COMMENT '联系人',
    contact_phone VARCHAR(30) COMMENT '联系电话',
    sort_order INT DEFAULT 0 COMMENT '排序号',
    remark VARCHAR(500) COMMENT '备注',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='物流节点表（口岸/中转站）';

-- =============================================
-- 运输管理模块
-- =============================================

-- 运输路线表
CREATE TABLE transport_route (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '路线ID',
    route_name VARCHAR(100) NOT NULL COMMENT '路线名称（如：曼谷→磨憨→昆明）',
    start_warehouse_id BIGINT COMMENT '起点仓库ID',
    end_warehouse_id BIGINT COMMENT '终点仓库ID',
    start_point VARCHAR(100) COMMENT '起点名称（如：曼谷冷链中心）',
    end_point VARCHAR(100) COMMENT '终点名称（如：昆明销地仓）',
    waypoints VARCHAR(500) COMMENT '途经节点ID，逗号分隔（如：1,2,3）对应logistics_node.id',
    route_distance DECIMAL(10,2) COMMENT '里程(公里)',
    expected_duration INT COMMENT '预计耗时(小时)',
    route_status INT DEFAULT 1 COMMENT '状态：0-停用，1-启用',
    remark VARCHAR(255) COMMENT '备注',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (start_warehouse_id) REFERENCES warehouse(id),
    FOREIGN KEY (end_warehouse_id) REFERENCES warehouse(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='运输路线表';

-- 运输任务表
CREATE TABLE transport_task (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '任务ID',
    task_no VARCHAR(64) NOT NULL UNIQUE COMMENT '任务编号',
    route_id BIGINT NOT NULL COMMENT '路线ID',
    vehicle_id BIGINT NOT NULL COMMENT '车辆ID',
    driver_id BIGINT NOT NULL COMMENT '司机ID',
    order_no VARCHAR(64) COMMENT '关联采购单号',
    cargo_type VARCHAR(100) NOT NULL COMMENT '货物类型（如：金枕头榴莲）',
    require_temp DECIMAL(5,1) NOT NULL COMMENT '要求运输温度(°C)',
    plan_start_time DATETIME NOT NULL COMMENT '计划出发时间',
    plan_end_time DATETIME NOT NULL COMMENT '计划到达时间',
    actual_start_time DATETIME COMMENT '实际出发时间',
    actual_end_time DATETIME COMMENT '实际到达时间',
    task_status INT DEFAULT 0 COMMENT '状态：0-待出发，1-运输中，2-已完成，3-已取消',
    remark VARCHAR(512) COMMENT '备注',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (route_id) REFERENCES transport_route(id),
    FOREIGN KEY (vehicle_id) REFERENCES vehicle(id),
    FOREIGN KEY (driver_id) REFERENCES driver(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='运输任务表';

-- 温度监控表
CREATE TABLE temperature (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '温度记录ID',
    task_id VARCHAR(64) COMMENT '任务编号（关联transport_task.task_no）',
    vehicle_plate VARCHAR(32) COMMENT '车牌号',
    current_temp DECIMAL(5,2) COMMENT '当前温度(°C)',
    min_temp DECIMAL(5,2) COMMENT '温控下限(°C)',
    max_temp DECIMAL(5,2) COMMENT '温控上限(°C)',
    status INT DEFAULT 1 COMMENT '状态：0-异常，1-正常',
    record_time DATETIME COMMENT '记录时间',
    location VARCHAR(200) COMMENT '监测位置（对应logistics_node.node_name）',
    remark VARCHAR(500) COMMENT '备注',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_task_id (task_id),
    INDEX idx_vehicle_plate (vehicle_plate),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='温度监控表';

-- 运输实时监控表
CREATE TABLE transport_monitor (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '监控ID',
    task_id BIGINT NOT NULL COMMENT '运输任务ID',
    vehicle_id BIGINT NOT NULL COMMENT '车辆ID',
    record_time DATETIME NOT NULL COMMENT '采集时间',
    current_temp DECIMAL(5,1) NOT NULL COMMENT '车厢实时温度(°C)',
    current_humidity INT COMMENT '实时湿度(%)',
    location VARCHAR(255) COMMENT '当前位置',
    speed DECIMAL(5,1) COMMENT '车速(km/h)',
    temp_status INT DEFAULT 0 COMMENT '温度状态：0-正常，1-偏高，2-偏低',
    device_no VARCHAR(64) COMMENT '物联网设备编号',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='运输实时监控表';

-- 运输异常记录表
CREATE TABLE transport_exception (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '异常ID',
    task_id BIGINT NOT NULL COMMENT '运输任务ID',
    exception_type VARCHAR(32) NOT NULL COMMENT '异常类型：温度异常/车辆故障/延时/通关异常',
    exception_desc VARCHAR(512) NOT NULL COMMENT '异常描述',
    handle_status INT DEFAULT 0 COMMENT '处理状态：0-未处理，1-处理中，2-已处理',
    handle_result VARCHAR(512) COMMENT '处理结果',
    exception_time DATETIME NOT NULL COMMENT '异常发生时间',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES transport_task(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='运输异常记录表';

-- =============================================
-- 采购管理模块
-- =============================================

-- 采购订单表
CREATE TABLE purchase_order (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '采购单ID',
    order_no VARCHAR(64) NOT NULL UNIQUE COMMENT '采购单号',
    supplier_id BIGINT NOT NULL COMMENT '供应商ID',
    warehouse_id BIGINT NOT NULL COMMENT '入库仓库ID',
    total_amount DECIMAL(12,2) COMMENT '订单总金额',
    currency VARCHAR(10) DEFAULT 'CNY' COMMENT '币种：CNY-人民币/USD-美元/THB-泰铢/VND-越南盾',
    order_status INT DEFAULT 0 COMMENT '状态：0-待确认，1-已确认，2-运输中，3-已签收，4-已取消',
    order_time DATETIME NOT NULL COMMENT '下单时间',
    remark VARCHAR(255) COMMENT '备注',
    customer_id BIGINT COMMENT 'C端客户ID',
    payment_status TINYINT DEFAULT 0 COMMENT '结算状态：0-未支付，1-已支付，2-已退款',
    pay_time DATETIME COMMENT '支付时间',
    supplier_confirm_time DATETIME COMMENT '供应商接单确认时间',
    supplier_confirm_by VARCHAR(50) COMMENT '供应商接单确认操作人',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES supplier(id),
    FOREIGN KEY (warehouse_id) REFERENCES warehouse(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采购订单表';

-- 采购订单明细表
CREATE TABLE purchase_order_item (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '明细ID',
    order_no VARCHAR(64) NOT NULL COMMENT '关联采购单号',
    goods_id BIGINT NOT NULL COMMENT '商品ID',
    goods_num DECIMAL(10,2) NOT NULL COMMENT '采购数量',
    unit_price DECIMAL(10,2) NOT NULL COMMENT '单价',
    subtotal DECIMAL(12,2) NOT NULL COMMENT '小计金额',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (goods_id) REFERENCES goods(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='采购订单明细表';

-- 通关记录表
CREATE TABLE customs_declaration (
    id BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '报关ID',
    order_no VARCHAR(64) NOT NULL COMMENT '采购单号',
    declaration_no VARCHAR(64) NOT NULL COMMENT '报关单号',
    cargo_name VARCHAR(100) COMMENT '货物名称',
    origin VARCHAR(50) COMMENT '产地',
    weight DECIMAL(12,2) COMMENT '重量(kg)',
    value DECIMAL(12,2) COMMENT '货值',
    port VARCHAR(50) COMMENT '口岸',
    customs_status TINYINT DEFAULT 0 COMMENT '通关状态：0-待申报，1-申报中，2-查验中，3-已放行',
    declare_time DATETIME COMMENT '申报时间',
    remark VARCHAR(255) COMMENT '备注',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='通关记录表';

-- =============================================
-- 测试数据 - 东南亚跨境水果冷链场景
-- 背景：泰国/越南陆路→中国云南/广西口岸→内地销地仓
-- =============================================

-- 角色
INSERT INTO sys_role (role_name, role_code, remark) VALUES
('超级管理员', 'ADMIN', '系统最高权限'),
('物流调度员', 'DISPATCHER', '负责运输任务调度'),
('只读查看员', 'VIEWER', '仅查看权限');

-- 用户
INSERT INTO sys_user (username, password, real_name, phone, email, role_id, status) VALUES
('admin', '$2a$10$x16zFX2JRSWGtm7WLFaXtuEu.2nu.UyMIzqXuh/tNSwe0JHy2q9l.', '系统管理员', '13800000000', 'admin@coldchain.com', 1, 1),
('dispatcher1', '$2a$10$x16zFX2JRSWGtm7WLFaXtuEu.2nu.UyMIzqXuh/tNSwe0JHy2q9l.', '张调度', '13800000001', 'zhang@coldchain.com', 2, 1),
('viewer1', '$2a$10$x16zFX2JRSWGtm7WLFaXtuEu.2nu.UyMIzqXuh/tNSwe0JHy2q9l.', '李查看', '13800000002', 'li@coldchain.com', 3, 1);

-- 权限
INSERT INTO sys_permission (permission_name, permission_code, parent_id, type, url) VALUES
('系统管理', 'system:manage', 0, 1, ''),
('用户管理', 'system:user:list', 1, 2, '/user/list'),
('角色管理', 'system:role:list', 1, 2, '/role/list');

-- 角色权限
INSERT INTO sys_role_permission (role_id, permission_id) VALUES (1,1), (1,2), (1,3);

-- =============================================
-- 清理旧数据，重建测试数据
-- 7个已完成 + 1个运输中（卡在清孔口岸）
-- =============================================

-- 1. 清空数据
DELETE FROM temperature WHERE id > 0;
DELETE FROM transport_monitor WHERE id > 0;
DELETE FROM transport_exception WHERE id > 0;
DELETE FROM customs_declaration WHERE id > 0;
DELETE FROM transport_task WHERE id > 0;
DELETE FROM vehicle WHERE id > 0;
DELETE FROM driver WHERE id > 0;
DELETE FROM transport_route WHERE id > 0;
DELETE FROM logistics_node WHERE id > 0;
DELETE FROM purchase_order_item WHERE id > 0;
DELETE FROM purchase_order WHERE id > 0;
DELETE FROM goods WHERE id > 0;
DELETE FROM warehouse WHERE id > 0;
DELETE FROM supplier WHERE id > 0;


-- 2. 重置自增
ALTER TABLE vehicle AUTO_INCREMENT = 1;
ALTER TABLE driver AUTO_INCREMENT = 1;
ALTER TABLE transport_task AUTO_INCREMENT = 1;
ALTER TABLE temperature AUTO_INCREMENT = 1;
ALTER TABLE transport_route AUTO_INCREMENT = 1;
ALTER TABLE logistics_node AUTO_INCREMENT = 1;
ALTER TABLE goods AUTO_INCREMENT = 1;
ALTER TABLE warehouse AUTO_INCREMENT = 1;
ALTER TABLE supplier AUTO_INCREMENT = 1;
ALTER TABLE purchase_order AUTO_INCREMENT = 1;
ALTER TABLE purchase_order_item AUTO_INCREMENT = 1;

-- =============================================
-- 供应商
-- =============================================
INSERT INTO supplier (supplier_name, contact_person, phone, address, business_scope) VALUES
                                                                                         ('泰国尖竹汶榴莲合作社', 'Somchai', '+66-81-2345678', '泰国尖竹汶府', '金枕头榴莲、干尧榴莲'),
                                                                                         ('越南岘港火龙果基地', 'Nguyen Van A', '+84-90-1234567', '越南岘港市', '红心火龙果、白心火龙果'),
                                                                                         ('泰国清迈山竹种植园', 'Preecha', '+66-80-9876543', '泰国清迈府', '山竹、红毛丹、龙宫果'),
                                                                                         ('越南大叻果蔬公司', 'Tran Thi B', '+84-91-2345678', '越南林同省大叻市', '芒果、龙眼、荔枝'),
                                                                                         ('泰国达叻榴莲出口公司', 'Chaiwat', '+66-89-5551234', '泰国达叻府', '金枕头榴莲、青尼榴莲'),
                                                                                         ('泰国海鲜出口有限公司', 'Somsak', '+66-82-3334444', '泰国罗勇府', '黑虎虾、巴沙鱼'),
                                                                                         ('越南河内肉制品厂', 'Hoang Minh', '+84-92-5556666', '越南河内市', '冷鲜猪肉、牛肉卷'),
                                                                                         ('曼谷速冻食品工厂', 'Nara', '+66-2-9998888', '泰国曼谷市', '春卷、虾饺、速冻面点');

-- =============================================
-- 仓库
-- =============================================
INSERT INTO warehouse (warehouse_name, warehouse_type, address, manager_name, manager_phone, min_temp, max_temp) VALUES
                                                                                                                     ('磨憨口岸冷链仓', '口岸仓', '云南省西双版纳州勐腊县磨憨口岸', '陈仓管', '13900010001', 2.0, 10.0),
                                                                                                                     ('凭祥口岸冷链仓', '口岸仓', '广西崇左市凭祥友谊关口岸', '黄仓管', '13900010002', 2.0, 10.0),
                                                                                                                     ('昆明销地仓', '销地仓', '云南省昆明市呈贡区斗南冷链物流园', '赵仓管', '13900010003', 2.0, 8.0),
                                                                                                                     ('广州销地仓', '销地仓', '广东省广州市白云区江南水果批发市场', '林仓管', '13900010004', 2.0, 8.0),
                                                                                                                     ('成都销地仓', '销地仓', '四川省成都市龙泉驿区水果集散中心', '周仓管', '13900010006', 2.0, 8.0),
                                                                                                                     ('曼谷冷链中心', '口岸仓', '泰国曼谷Lat Krabang冷链物流园', 'Prasert', '+66-2-1234567', 2.0, 12.0);

-- =============================================
-- 货物
-- =============================================
INSERT INTO goods (goods_no, goods_name, goods_category, supplier_id, standard_temp, standard_humidity, shelf_life, unit, price) VALUES
                                                                                                                                     ('FRUIT-001', '金枕头榴莲', '水果', 1, 4.0, 85, 15, 'kg', 68.00),
                                                                                                                                     ('FRUIT-002', '红心火龙果', '水果', 2, 5.0, 80, 20, 'kg', 22.00),
                                                                                                                                     ('FRUIT-003', '泰国山竹', '水果', 3, 8.0, 85, 18, 'kg', 45.00),
                                                                                                                                     ('FRUIT-007', '泰国龙宫果', '水果', 3, 6.0, 82, 10, 'kg', 52.00),
                                                                                                                                     ('FRUIT-008', '干尧榴莲', '水果', 5, 4.0, 85, 15, 'kg', 55.00),
                                                                                                                                     ('SEA-001', '越南黑虎虾', '生鲜水产', 6, -1.0, 88, 7, 'kg', 85.00),
                                                                                                                                     ('MEAT-001', '泰式冷鲜猪肉', '冷冻肉品', 7, -2.0, 80, 12, 'kg', 48.00),
                                                                                                                                     ('FROZEN-001', '东南亚鲜虾春卷', '速冻食品', 8, -10.0, 75, 60, '箱', 120.00),
                                                                                                                                     ('MILK-001', '泰国鲜椰奶', '乳制品', 1, 4.0, 72, 8, 'L', 38.00);

-- =============================================
-- 物流节点
-- =============================================
INSERT INTO logistics_node (node_code, node_name, node_type, location, contact_person, contact_phone, sort_order, remark) VALUES
                                                                                                                              ('N001', '曼谷冷链中心', 'warehouse', '泰国曼谷Lat Krabang冷链物流园', 'Prasert', '+66-2-1234567', 1, '起点装车'),
                                                                                                                              ('N002', '清迈中转站', 'transit', '泰国清迈府沙拉披县', 'Somchai', '+66-81-2345678', 2, '途中检查'),
                                                                                                                              ('N003', '清孔口岸', 'customs', '泰国清莱府清孔县', '边境官员A', '+66-53-123456', 3, '泰国出境'),
                                                                                                                              ('N004', '磨憨口岸', 'customs', '中国云南省西双版纳州磨憨口岸', '陈关员', '13900020001', 4, '中国入境'),
                                                                                                                              ('N005', '昆明销地仓', 'delivery', '中国云南省昆明市呈贡区', '赵仓管', '13900010003', 5, '终点'),
                                                                                                                              ('N006', '廊开中转站', 'transit', '泰国廊开府', 'Prasong', '+66-42-412345', 2, '渡口中转'),
                                                                                                                              ('N007', '万象中转站', 'transit', '老挝万象市', 'Bounmy', '+856-21-123456', 3, '老挝中转'),
                                                                                                                              ('N008', '磨丁口岸', 'customs', '老挝琅南塔省磨丁口岸', '老挝海关', '+856-81-654321', 4, '老挝出境'),
                                                                                                                              ('N009', '大叻集货点', 'warehouse', '越南林同省大叻市', 'Tran Thi B', '+84-91-2345678', 1, '起点'),
                                                                                                                              ('N010', '河内中转站', 'transit', '越南河内市', 'Nguyen Van C', '+84-24-1234567', 2, '北部中转'),
                                                                                                                              ('N011', '友谊关口岸', 'customs', '中国广西凭祥友谊关口岸', '李关员', '13900020002', 3, '中越口岸'),
                                                                                                                              ('N012', '凭祥口岸仓', 'warehouse', '中国广西凭祥市边境贸易区', '黄仓管', '13900010002', 4, '入境暂存'),
                                                                                                                              ('N013', '广州销地仓', 'delivery', '中国广东省广州市白云区', '林仓管', '13900010004', 5, '终点');

-- =============================================
-- 司机（8人）
-- =============================================
INSERT INTO driver (driver_name, phone, license_no, license_type, age, driving_years, vehicle_plate, monthly_tasks, status) VALUES
                                                                                                                                ('张德胜', '13800030001', '530102197801010001', 'A1', 46, 20, '云A12345', 2, 'active'),
                                                                                                                                ('李国栋', '13800030002', '530102198502020002', 'A2', 39, 15, '云A67890', 2, 'active'),
                                                                                                                                ('王海峰', '13800030003', '450102198003030003', 'A1', 44, 18, '桂A88888', 2, 'active'),
                                                                                                                                ('赵明辉', '13800030004', '530102199205050005', 'B2', 32, 8, '桂B66666', 1, 'active'),
                                                                                                                                ('刘建平', '13800030005', '530102198808080006', 'A2', 36, 12, '云B55555', 1, 'active'),
                                                                                                                                ('马永强', '13800030006', '450102198706060007', 'A1', 37, 14, '桂C11111', 1, 'active'),
                                                                                                                                ('陈伟明', '13800030007', '530102199001010008', 'A2', 34, 10, '云C22222', 1, 'active'),
                                                                                                                                ('黄志强', '13800030008', '450102198905050009', 'A1', 35, 11, '桂D33333', 1, 'active');

-- =============================================
-- 车辆（8辆，一一对应8个任务）
-- =============================================
INSERT INTO vehicle (plate_no, vehicle_type, max_load, temp_min, temp_max, driver_id, vehicle_status) VALUES
                                                                                                          ('云A12345', '冷链车', 10.0, -5.0, 25.0, 1, 1),
                                                                                                          ('云A67890', '冷藏车', 8.0, -5.0, 25.0, 2, 1),
                                                                                                          ('桂A88888', '冷链车', 12.0, -5.0, 25.0, 3, 1),
                                                                                                          ('桂B66666', '冷藏车', 10.0, -5.0, 25.0, 4, 1),
                                                                                                          ('云B55555', '冷链车', 10.0, -5.0, 25.0, 5, 1),
                                                                                                          ('桂C11111', '冷链车', 10.0, -5.0, 25.0, 6, 1),
                                                                                                          ('云C22222', '冷藏车', 8.0, -5.0, 25.0, 7, 1),
                                                                                                          ('桂D33333', '冷链车', 12.0, -5.0, 25.0, 8, 1);

-- =============================================
-- 运输路线
-- =============================================
INSERT INTO transport_route (route_name, start_warehouse_id, end_warehouse_id, start_point, end_point, waypoints, route_distance, expected_duration, route_status, remark) VALUES
                                                                                                                                                                               ('曼谷→磨憨→昆明（R3A公路）', 6, 3, '曼谷冷链中心', '昆明销地仓', '1,2,3,4,5', 1850.0, 48, 1, 'R3A公路主线'),
                                                                                                                                                                               ('曼谷→万象→磨憨→昆明', 6, 3, '曼谷冷链中心', '昆明销地仓', '1,6,7,8,4,5', 1980.0, 52, 1, '经万象替代路线'),
                                                                                                                                                                               ('曼谷→磨憨→成都', 6, 5, '曼谷冷链中心', '成都销地仓', '1,2,3,4', 2200.0, 58, 1, '北上成都'),
                                                                                                                                                                               ('大叻→友谊关→广州', 2, 4, '越南大叻集货点', '广州销地仓', '9,10,11,12,13', 1680.0, 42, 1, '越南线路');

-- =============================================
-- 采购订单
-- =============================================
INSERT INTO purchase_order (order_no, supplier_id, warehouse_id, total_amount, currency, order_status, order_time, remark) VALUES
                                                                                                                               ('PO-20260515-001', 1, 3, 68000.00, 'CNY', 3, '2026-05-15 10:00:00', '金枕头榴莲1000kg'),
                                                                                                                               ('PO-20260516-001', 2, 4, 44000.00, 'CNY', 3, '2026-05-16 14:00:00', '红心火龙果2000kg'),
                                                                                                                               ('PO-20260517-001', 3, 5, 97000.00, 'CNY', 3, '2026-05-17 09:00:00', '山竹+龙宫果'),
                                                                                                                               ('PO-20260518-001', 5, 3, 55000.00, 'CNY', 3, '2026-05-18 11:00:00', '干尧榴莲1000kg'),
                                                                                                                               ('PO-20260519-001', 6, 3, 85000.00, 'CNY', 3, '2026-05-19 09:00:00', '黑虎虾1000kg'),
                                                                                                                               ('PO-20260520-001', 7, 4, 48000.00, 'CNY', 3, '2026-05-20 11:00:00', '冷鲜猪肉1000kg'),
                                                                                                                               ('PO-20260521-001', 8, 3, 60000.00, 'CNY', 3, '2026-05-21 08:00:00', '速冻春卷500箱'),
                                                                                                                               ('PO-20260522-001', 1, 3, 38000.00, 'CNY', 2, '2026-05-22 14:00:00', '鲜椰奶1000L');

INSERT INTO purchase_order_item (order_no, goods_id, goods_num, unit_price, subtotal) VALUES
                                                                                          ('PO-20260515-001', 1, 1000.00, 68.00, 68000.00),
                                                                                          ('PO-20260516-001', 2, 2000.00, 22.00, 44000.00),
                                                                                          ('PO-20260517-001', 3, 1000.00, 45.00, 45000.00),
                                                                                          ('PO-20260517-001', 4, 1000.00, 52.00, 52000.00),
                                                                                          ('PO-20260518-001', 5, 1000.00, 55.00, 55000.00),
                                                                                          ('PO-20260519-001', 6, 1000.00, 85.00, 85000.00),
                                                                                          ('PO-20260520-001', 7, 1000.00, 48.00, 48000.00),
                                                                                          ('PO-20260521-001', 8, 500.00, 120.00, 60000.00),
                                                                                          ('PO-20260522-001', 9, 1000.00, 38.00, 38000.00);

-- =============================================
-- 运输任务（7个已完成 + 1个运输中）
-- =============================================
INSERT INTO transport_task (task_no, route_id, vehicle_id, driver_id, order_no, cargo_type, require_temp, plan_start_time, plan_end_time, actual_start_time, actual_end_time, task_status, remark) VALUES
                                                                                                                                                                                                       ('TK-20260520-001', 1, 1, 1, 'PO-20260515-001', '金枕头榴莲', 4.0, '2026-05-20 08:00:00', '2026-05-22 08:00:00', '2026-05-20 08:30:00', '2026-05-21 18:00:00', 2, 'R3A公路，全程正常'),
                                                                                                                                                                                                       ('TK-20260520-002', 4, 3, 3, 'PO-20260516-001', '红心火龙果', 5.0, '2026-05-20 06:00:00', '2026-05-21 22:00:00', '2026-05-20 06:15:00', '2026-05-21 19:30:00', 2, '越南线路，凭祥口岸仓曾短暂超温已修复'),
                                                                                                                                                                                                       ('TK-20260521-001', 3, 5, 5, 'PO-20260517-001', '泰国山竹+龙宫果', 6.0, '2026-05-21 06:00:00', '2026-05-23 16:00:00', '2026-05-21 06:10:00', '2026-05-23 15:00:00', 2, '北上成都，全程正常'),
                                                                                                                                                                                                       ('TK-20260521-002', 2, 2, 2, 'PO-20260518-001', '干尧榴莲', 4.0, '2026-05-21 10:00:00', '2026-05-23 14:00:00', '2026-05-21 10:20:00', '2026-05-23 12:00:00', 2, '经万象路线，磨憨口岸曾超温已处理'),
                                                                                                                                                                                                       ('TK-20260522-001', 1, 6, 6, 'PO-20260519-001', '越南黑虎虾', -1.0, '2026-05-22 06:00:00', '2026-05-24 06:00:00', '2026-05-22 06:15:00', '2026-05-24 05:00:00', 2, '水产冷链，清孔口岸短暂超温已恢复'),
                                                                                                                                                                                                       ('TK-20260522-002', 4, 7, 7, 'PO-20260520-001', '泰式冷鲜猪肉', -2.0, '2026-05-22 12:00:00', '2026-05-24 02:00:00', '2026-05-22 12:30:00', '2026-05-24 01:00:00', 2, '越南线路，友谊关口岸短暂超温已修复'),
                                                                                                                                                                                                       ('TK-20260523-001', 2, 4, 4, 'PO-20260521-001', '东南亚鲜虾春卷', -10.0, '2026-05-23 08:00:00', '2026-05-25 12:00:00', '2026-05-23 08:20:00', '2026-05-25 10:00:00', 2, '速冻食品，全程正常'),
                                                                                                                                                                                                       ('TK-20260523-002', 1, 8, 8, 'PO-20260522-001', '泰国鲜椰奶', 4.0, '2026-05-23 14:00:00', '2026-05-25 14:00:00', '2026-05-23 14:15:00', NULL, 1, '运输中，卡在清孔口岸通关中');

-- =============================================
-- 温度记录（已完成7个有完整记录，TK-008只到清孔口岸）
-- =============================================
-- TK-20260520-001：5个站点，全程正常
INSERT INTO temperature (task_id, vehicle_plate, current_temp, min_temp, max_temp, status, record_time, location) VALUES
                                                                                                                      ('TK-20260520-001','云A12345',4.2,2.0,6.0,1,'2026-05-20 08:45:00','曼谷冷链中心'),
                                                                                                                      ('TK-20260520-001','云A12345',4.5,2.0,6.0,1,'2026-05-20 16:00:00','清迈中转站'),
                                                                                                                      ('TK-20260520-001','云A12345',5.0,2.0,6.0,1,'2026-05-20 23:00:00','清孔口岸'),
                                                                                                                      ('TK-20260520-001','云A12345',4.8,2.0,6.0,1,'2026-05-21 05:00:00','磨憨口岸'),
                                                                                                                      ('TK-20260520-001','云A12345',4.0,2.0,6.0,1,'2026-05-21 18:00:00','昆明销地仓');

-- TK-20260520-002：5个站点，凭祥口岸仓异常
INSERT INTO temperature (task_id, vehicle_plate, current_temp, min_temp, max_temp, status, record_time, location) VALUES
                                                                                                                      ('TK-20260520-002','桂A88888',5.2,3.0,7.0,1,'2026-05-20 06:30:00','大叻集货点'),
                                                                                                                      ('TK-20260520-002','桂A88888',5.8,3.0,7.0,1,'2026-05-20 14:00:00','河内中转站'),
                                                                                                                      ('TK-20260520-002','桂A88888',6.0,3.0,7.0,1,'2026-05-20 20:00:00','友谊关口岸'),
                                                                                                                      ('TK-20260520-002','桂A88888',11.2,3.0,7.0,0,'2026-05-21 01:00:00','凭祥口岸仓'),
                                                                                                                      ('TK-20260520-002','桂A88888',5.5,3.0,7.0,1,'2026-05-21 19:30:00','广州销地仓');

-- TK-20260521-001：4个站点，全程正常
INSERT INTO temperature (task_id, vehicle_plate, current_temp, min_temp, max_temp, status, record_time, location) VALUES
                                                                                                                      ('TK-20260521-001','云B55555',6.1,4.0,8.0,1,'2026-05-21 06:10:00','曼谷冷链中心'),
                                                                                                                      ('TK-20260521-001','云B55555',6.3,4.0,8.0,1,'2026-05-21 20:00:00','清迈中转站'),
                                                                                                                      ('TK-20260521-001','云B55555',6.5,4.0,8.0,1,'2026-05-22 06:00:00','清孔口岸'),
                                                                                                                      ('TK-20260521-001','云B55555',6.0,4.0,8.0,1,'2026-05-23 15:00:00','磨憨口岸');

-- TK-20260521-002：6个站点，磨憨口岸异常
INSERT INTO temperature (task_id, vehicle_plate, current_temp, min_temp, max_temp, status, record_time, location) VALUES
                                                                                                                      ('TK-20260521-002','云A67890',4.1,2.0,6.0,1,'2026-05-21 10:30:00','曼谷冷链中心'),
                                                                                                                      ('TK-20260521-002','云A67890',4.3,2.0,6.0,1,'2026-05-21 20:00:00','廊开中转站'),
                                                                                                                      ('TK-20260521-002','云A67890',4.5,2.0,6.0,1,'2026-05-22 06:00:00','万象中转站'),
                                                                                                                      ('TK-20260521-002','云A67890',4.2,2.0,6.0,1,'2026-05-22 18:00:00','磨丁口岸'),
                                                                                                                      ('TK-20260521-002','云A67890',11.0,2.0,6.0,0,'2026-05-23 02:00:00','磨憨口岸'),
                                                                                                                      ('TK-20260521-002','云A67890',4.0,2.0,6.0,1,'2026-05-23 12:00:00','昆明销地仓');

-- TK-20260522-001：5个站点，清孔口岸异常
INSERT INTO temperature (task_id, vehicle_plate, current_temp, min_temp, max_temp, status, record_time, location) VALUES
                                                                                                                      ('TK-20260522-001','桂C11111',-1.2,-3.0,1.0,1,'2026-05-22 06:30:00','曼谷冷链中心'),
                                                                                                                      ('TK-20260522-001','桂C11111',-0.9,-3.0,1.0,1,'2026-05-22 16:00:00','清迈中转站'),
                                                                                                                      ('TK-20260522-001','桂C11111',1.5,-3.0,1.0,0,'2026-05-23 00:00:00','清孔口岸'),
                                                                                                                      ('TK-20260522-001','桂C11111',-0.5,-3.0,1.0,1,'2026-05-23 10:00:00','磨憨口岸'),
                                                                                                                      ('TK-20260522-001','桂C11111',-1.0,-3.0,1.0,1,'2026-05-24 05:00:00','昆明销地仓');

-- TK-20260522-002：5个站点，友谊关口岸异常
INSERT INTO temperature (task_id, vehicle_plate, current_temp, min_temp, max_temp, status, record_time, location) VALUES
                                                                                                                      ('TK-20260522-002','云C22222',-2.1,-4.0,0.0,1,'2026-05-22 13:00:00','大叻集货点'),
                                                                                                                      ('TK-20260522-002','云C22222',-1.8,-4.0,0.0,1,'2026-05-22 22:00:00','河内中转站'),
                                                                                                                      ('TK-20260522-002','云C22222',0.5,-4.0,0.0,0,'2026-05-23 06:00:00','友谊关口岸'),
                                                                                                                      ('TK-20260522-002','云C22222',-1.9,-4.0,0.0,1,'2026-05-23 16:00:00','凭祥口岸仓'),
                                                                                                                      ('TK-20260522-002','云C22222',-2.0,-4.0,0.0,1,'2026-05-24 01:00:00','广州销地仓');

-- TK-20260523-001：6个站点，全程正常
INSERT INTO temperature (task_id, vehicle_plate, current_temp, min_temp, max_temp, status, record_time, location) VALUES
                                                                                                                      ('TK-20260523-001','桂B66666',-10.5,-12.0,-8.0,1,'2026-05-23 08:30:00','曼谷冷链中心'),
                                                                                                                      ('TK-20260523-001','桂B66666',-10.2,-12.0,-8.0,1,'2026-05-23 18:00:00','廊开中转站'),
                                                                                                                      ('TK-20260523-001','桂B66666',-9.9,-12.0,-8.0,1,'2026-05-24 04:00:00','万象中转站'),
                                                                                                                      ('TK-20260523-001','桂B66666',-10.7,-12.0,-8.0,1,'2026-05-24 16:00:00','磨丁口岸'),
                                                                                                                      ('TK-20260523-001','桂B66666',-11.0,-12.0,-8.0,1,'2026-05-25 02:00:00','磨憨口岸'),
                                                                                                                      ('TK-20260523-001','桂B66666',-10.8,-12.0,-8.0,1,'2026-05-25 10:00:00','昆明销地仓');

-- TK-20260523-002：仅前3个站点，卡在清孔口岸
INSERT INTO temperature (task_id, vehicle_plate, current_temp, min_temp, max_temp, status, record_time, location) VALUES
                                                                                                                      ('TK-20260523-002','桂D33333',4.1,2.0,6.0,1,'2026-05-23 14:30:00','曼谷冷链中心'),
                                                                                                                      ('TK-20260523-002','桂D33333',4.3,2.0,6.0,1,'2026-05-24 02:00:00','清迈中转站'),
                                                                                                                      ('TK-20260523-002','桂D33333',6.2,2.0,6.0,0,'2026-05-24 12:00:00','清孔口岸');

-- =============================================
-- 通关记录（7个已放行 + 1个查验中）
-- =============================================
INSERT INTO customs_declaration (order_no, declaration_no, cargo_name, origin, weight, value, port, customs_status, declare_time) VALUES
                                                                                                                                      ('TK-20260520-001','CN-MH-20260520001','金枕头榴莲','泰国',1000.00,68000.00,'磨憨口岸',3,'2026-05-21 05:00:00'),
                                                                                                                                      ('TK-20260520-002','CN-YY-20260520002','红心火龙果','越南',2000.00,44000.00,'友谊关口岸',3,'2026-05-20 20:00:00'),
                                                                                                                                      ('TK-20260521-001','CN-MH-20260521003','泰国山竹+龙宫果','泰国',2000.00,97000.00,'磨憨口岸',3,'2026-05-22 06:00:00'),
                                                                                                                                      ('TK-20260521-002','CN-MD-20260521004','干尧榴莲','泰国',1000.00,55000.00,'磨丁口岸',3,'2026-05-22 18:00:00'),
                                                                                                                                      ('TK-20260522-001','CN-MH-20260522005','越南黑虎虾','越南',1000.00,85000.00,'磨憨口岸',3,'2026-05-23 10:00:00'),
                                                                                                                                      ('TK-20260522-002','CN-YY-20260522006','泰式冷鲜猪肉','越南',1000.00,48000.00,'友谊关口岸',3,'2026-05-23 06:00:00'),
                                                                                                                                      ('TK-20260523-001','CN-MD-20260523007','东南亚鲜虾春卷','泰国',500.00,60000.00,'磨丁口岸',3,'2026-05-24 16:00:00'),
                                                                                                                                      ('TK-20260523-002','CN-MH-20260523008','泰国鲜椰奶','泰国',1000.00,38000.00,'清孔口岸',2,'2026-05-24 12:00:00');

-- =============================================
-- 异常记录
-- =============================================
INSERT INTO transport_exception (task_id, exception_type, exception_desc, handle_status, handle_result, exception_time) VALUES
                                                                                                                            (2,'温度异常','火龙果凭祥口岸仓温度升至11.2°C',2,'启动备用制冷机组，温度恢复','2026-05-21 01:00:00'),
                                                                                                                            (4,'温度异常','干尧榴莲磨憨口岸温度异常升至11.0°C',2,'加强制冷，温度恢复正常','2026-05-23 02:00:00'),
                                                                                                                            (5,'温度异常','黑虎虾清孔口岸温度升至1.5°C',2,'重启制冷机组，温度恢复','2026-05-23 00:00:00'),
                                                                                                                            (6,'温度异常','冷鲜猪肉友谊关口岸温度升至0.5°C',2,'切换备用冷机，30分钟恢复','2026-05-23 06:00:00'),
                                                                                                                            (8,'温度异常','鲜椰奶清孔口岸温度超标至6.2°C',1,'等待口岸放行后检修','2026-05-24 12:00:00'),
                                                                                                                            (8,'通关异常','清孔口岸通关延迟，货物滞留',0,NULL,'2026-05-24 12:00:00');
-- 新增用户
INSERT INTO sys_user (username, password, real_name, phone, email, role_id, status) VALUES
                                                                                                                                                                                ('dispatcher2', '$2a$10$x16zFX2JRSWGtm7WLFaXtuEu.2nu.UyMIzqXuh/tNSwe0JHy2q9l.', '刘调度', '13800000003', 'liu@coldchain.com', 2, 1),
                                                                                        ('warehouse1', '$2a$10$x16zFX2JRSWGtm7WLFaXtuEu.2nu.UyMIzqXuh/tNSwe0JHy2q9l.', '陈仓管', '13900010001', 'chen@coldchain.com', 3, 1),
                                                                                        ('driver_zhang', '$2a$10$x16zFX2JRSWGtm7WLFaXtuEu.2nu.UyMIzqXuh/tNSwe0JHy2q9l.', '张德胜', '13800030001', 'zhangds@coldchain.com', 3, 1),
                                                                                        ('driver_wang', '$2a$10$x16zFX2JRSWGtm7WLFaXtuEu.2nu.UyMIzqXuh/tNSwe0JHy2q9l.', '王海峰', '13800030003', 'wanghf@coldchain.com', 3, 1);

-- 新增中国入境司机字段
ALTER TABLE transport_task ADD COLUMN customs_driver_id BIGINT COMMENT '入境后中国司机ID' AFTER driver_id;
ALTER TABLE transport_task ADD FOREIGN KEY (customs_driver_id) REFERENCES driver(id);

-- 司机表加国籍
ALTER TABLE driver ADD COLUMN nationality VARCHAR(20) DEFAULT '中国';

-- 更新司机国籍
UPDATE driver SET nationality = '中国' WHERE id IN (1,2,3,4);
UPDATE driver SET nationality = '泰国' WHERE id IN (5,6);
UPDATE driver SET nationality = '越南' WHERE id IN (7,8);

-- 更新任务：泰国/越南司机 → 口岸换中国司机
UPDATE transport_task SET driver_id = 5, customs_driver_id = 1 WHERE id = 1;  -- 泰国→中国
UPDATE transport_task SET driver_id = 7, customs_driver_id = 2 WHERE id = 2;  -- 越南→中国
UPDATE transport_task SET driver_id = 6, customs_driver_id = 3 WHERE id = 3;  -- 泰国→中国
UPDATE transport_task SET driver_id = 8, customs_driver_id = 4 WHERE id = 4;  -- 越南→中国
UPDATE transport_task SET driver_id = 5, customs_driver_id = 1 WHERE id = 5;  -- 泰国→中国
UPDATE transport_task SET driver_id = 7, customs_driver_id = 2 WHERE id = 6;  -- 越南→中国
UPDATE transport_task SET driver_id = 6, customs_driver_id = 3 WHERE id = 7;  -- 泰国→中国
UPDATE transport_task SET driver_id = 5, customs_driver_id = 4 WHERE id = 8;  -- 泰国→中国

-- 新增中国境内车辆字段
ALTER TABLE transport_task ADD COLUMN customs_vehicle_id BIGINT COMMENT '中国境内车辆ID' AFTER customs_driver_id;
ALTER TABLE transport_task ADD FOREIGN KEY (customs_vehicle_id) REFERENCES vehicle(id);

-- 新增 4 辆中国境内车辆（已有司机）
UPDATE vehicle SET driver_id = NULL WHERE driver_id IS NOT NULL;
INSERT INTO vehicle (plate_no, vehicle_type, max_load, temp_min, temp_max, driver_id, vehicle_status) VALUES
                                                                                                          ('云E11111', '冷链车', 10.0, -5.0, 25.0, 1, 1),
                                                                                                          ('云E22222', '冷藏车', 8.0, -5.0, 25.0, 2, 1),
                                                                                                          ('桂E33333', '冷链车', 12.0, -5.0, 25.0, 3, 1),
                                                                                                          ('云E44444', '冷藏车', 10.0, -5.0, 25.0, 4, 1);

-- 更新任务：口岸换中国车辆
UPDATE transport_task SET customs_vehicle_id = 9 WHERE id = 1;
UPDATE transport_task SET customs_vehicle_id = 11 WHERE id = 2;
UPDATE transport_task SET customs_vehicle_id = 10 WHERE id = 3;
UPDATE transport_task SET customs_vehicle_id = 12 WHERE id = 4;
UPDATE transport_task SET customs_vehicle_id = 9 WHERE id = 5;
UPDATE transport_task SET customs_vehicle_id = 11 WHERE id = 6;
UPDATE transport_task SET customs_vehicle_id = 10 WHERE id = 7;
UPDATE transport_task SET customs_vehicle_id = 12 WHERE id = 8;

-- 把现有8辆车改为境外车辆（泰国/越南牌照）
UPDATE vehicle SET plate_no = 'TH-12345' WHERE id = 1;
UPDATE vehicle SET plate_no = 'VN-67890' WHERE id = 2;
UPDATE vehicle SET plate_no = 'TH-88888' WHERE id = 3;
UPDATE vehicle SET plate_no = 'VN-66666' WHERE id = 4;
UPDATE vehicle SET plate_no = 'TH-55555' WHERE id = 5;
UPDATE vehicle SET plate_no = 'TH-11111' WHERE id = 6;
UPDATE vehicle SET plate_no = 'VN-22222' WHERE id = 7;
UPDATE vehicle SET plate_no = 'TH-33333' WHERE id = 8;

-- 新增4辆中国境内车辆
INSERT INTO vehicle (plate_no, vehicle_type, max_load, temp_min, temp_max, driver_id, vehicle_status) VALUES
                                                                                                          ('云E123456', '冷链车', 10.0, -5.0, 25.0, 1, 1),
                                                                                                          ('云E159875', '冷藏车', 8.0, -5.0, 25.0, 2, 1),
                                                                                                          ('桂E986454', '冷链车', 12.0, -5.0, 25.0, 3, 1),
                                                                                                          ('云E88A452', '冷藏车', 10.0, -5.0, 25.0, 4, 1);

-- 任务分配中国车辆
UPDATE transport_task SET customs_vehicle_id = 9 WHERE id IN (1, 5);
UPDATE transport_task SET customs_vehicle_id = 11 WHERE id IN (2, 6);
UPDATE transport_task SET customs_vehicle_id = 10 WHERE id IN (3, 7);
UPDATE transport_task SET customs_vehicle_id = 12 WHERE id IN (4, 8);

ALTER TABLE temperature ADD COLUMN current_humidity DECIMAL(5,1) COMMENT '当前湿度(%)' AFTER current_temp;

DESC temperature;

-- 1. 查看表结构中的湿度字段
SHOW FULL COLUMNS FROM temperature WHERE Field LIKE '%humidity%';

-- 2. 查看现有数据，确认湿度字段状态
SELECT id, task_id, vehicle_plate, current_temp, current_humidity,
       min_temp, max_temp, status, record_time, location
FROM temperature
ORDER BY record_time DESC
LIMIT 10;

-- 根据货物类型更新现有记录的湿度
-- 假设通过 task_id 可以关联到货物类型

-- TK-20260521-002 (冻品类，低温低湿)
UPDATE temperature SET current_humidity = 75.0 WHERE id = 40;

-- TK-20260523-001 (冷冻品，-10°C左右，湿度75-85%)
UPDATE temperature SET current_humidity = 78.0 WHERE id = 36;
UPDATE temperature SET current_humidity = 82.0 WHERE id = 35;
UPDATE temperature SET current_humidity = 80.5 WHERE id = 34;
UPDATE temperature SET current_humidity = 79.5 WHERE id = 33;
UPDATE temperature SET current_humidity = 81.0 WHERE id = 32;

-- TK-20260523-002 (生鲜水果，温度2-6°C，湿度85-95%)
UPDATE temperature SET current_humidity = 86.5 WHERE id = 39;  -- 异常温度，湿度正常
UPDATE temperature SET current_humidity = 90.0 WHERE id = 38;  -- 正常

-- TK-20260522-001 (冷鲜肉，温度-3~1°C，湿度75-85%)
UPDATE temperature SET current_humidity = 80.0 WHERE id = 25;

-- TK-20260522-002 (冷冻品，温度-4~0°C，湿度75-85%)
UPDATE temperature SET current_humidity = 77.5 WHERE id = 30;


-- 为所有 NULL 湿度的记录设置默认值（按温度范围分类）
UPDATE temperature
SET current_humidity = CASE
                           WHEN min_temp <= -8 THEN 80.0  -- 超低温：80%
                           WHEN min_temp >= 2 AND max_temp <= 8 THEN 90.0  -- 生鲜：90%
                           WHEN max_temp <= 1 THEN 80.0  -- 冷鲜：80%
                           ELSE 85.0  -- 默认：85%
    END
WHERE current_humidity IS NULL;


-- 更新湿度为正常数据
UPDATE temperature SET current_humidity = 90 WHERE id = 40;
UPDATE temperature SET current_humidity = 90 WHERE id = 36;
UPDATE temperature SET current_humidity = 90 WHERE id = 35;
UPDATE temperature SET current_humidity = 90 WHERE id = 34;
UPDATE temperature SET current_humidity = 82 WHERE id = 39;
UPDATE temperature SET current_humidity = 90 WHERE id = 25;
UPDATE temperature SET current_humidity = 90 WHERE id = 33;
UPDATE temperature SET current_humidity = 82 WHERE id = 38;
UPDATE temperature SET current_humidity = 78 WHERE id = 30;
UPDATE temperature SET current_humidity = 90 WHERE id = 32;
UPDATE temperature SET current_humidity = 78 WHERE id = 29;
UPDATE temperature SET current_humidity = 82 WHERE id = 37;
UPDATE temperature SET current_humidity = 90 WHERE id = 24;
UPDATE temperature SET current_humidity = 90 WHERE id = 31;
UPDATE temperature SET current_humidity = 78 WHERE id = 28;
UPDATE temperature SET current_humidity = 90 WHERE id = 23;
UPDATE temperature SET current_humidity = 78 WHERE id = 27;
UPDATE temperature SET current_humidity = 90 WHERE id = 22;
UPDATE temperature SET current_humidity = 78 WHERE id = 26;
UPDATE temperature SET current_humidity = 90 WHERE id = 21;

-- 查看所有角色
SELECT * FROM sys_role;

-- 查看角色对应的权限
SELECT r.id, r.role_name, r.role_code, p.permission_name, p.permission_code
FROM sys_role r
         LEFT JOIN sys_role_permission rp ON r.id = rp.role_id
         LEFT JOIN sys_permission p ON rp.permission_id = p.id
ORDER BY r.id, p.id;

-- 添加供货方和收货方角色
INSERT INTO sys_role (role_name, role_code, remark) VALUES
                                                        ('供货方', 'SUPPLIER', '供应商，查看自己货物和订单'),
                                                        ('收货方', 'RECEIVER', '收货方，查看订单和物流');

-- ==========================================
-- 重新整理用户角色（保留8个核心用户）
-- ==========================================

-- 1. 超级管理员（保留）
UPDATE sys_user SET role_id = 1, real_name = '系统管理员', status = 1 WHERE id = 1;

-- 2. 物流调度员（保留dispatcher1）
UPDATE sys_user SET role_id = 2, real_name = '张调度', status = 1 WHERE id = 6;

-- 3. 物流调度员2（保留dispatcher2）
UPDATE sys_user SET role_id = 2, real_name = '刘调度', status = 1 WHERE id = 7;

-- 4. 供货方1（改造viewer1）
UPDATE sys_user SET role_id = 4, real_name = '榴莲供应商李总', status = 1 WHERE id = 3;

-- 5. 供货方2（改造warehouse1）
UPDATE sys_user SET role_id = 4, real_name = '水产供应商陈总', status = 1 WHERE id = 8;

-- 6. 收货方1（改造张三）
UPDATE sys_user SET role_id = 5, real_name = '超市采购张三', status = 1 WHERE id = 5;

-- 7. 收货方2（改造driver_zhang）
UPDATE sys_user SET role_id = 5, real_name = '餐厅采购张德胜', status = 1 WHERE id = 9;

-- 8. 只读查看员（改造driver_wang）
UPDATE sys_user SET role_id = 3, real_name = '审计员王海峰', status = 1 WHERE id = 10;

-- ==========================================
-- 验证结果
-- ==========================================
SELECT
    u.id,
    u.username,
    u.real_name,
    r.role_name,
    u.status
FROM sys_user u
         LEFT JOIN sys_role r ON u.role_id = r.id
ORDER BY u.id;

-- ==========================================
-- 新增2条运输任务
-- ==========================================

-- 任务9：干尧榴莲 昆明→成都（用路线3）
INSERT INTO transport_task (task_no, route_id, vehicle_id, driver_id, order_no, cargo_type, require_temp, plan_start_time, plan_end_time, actual_start_time, task_status, remark)
VALUES
    ('TK-20260530-001', 3, 5, 1, 'PO-20260530-001', '干尧榴莲', 4.0, '2026-05-30 08:30:00', '2026-05-31 20:00:00', '2026-05-30 08:35:00', 1, '昆明→成都，生鲜水果冷链');

-- 任务10：山竹+龙宫果 昆明→万象（用路线2）
INSERT INTO transport_task (task_no, route_id, vehicle_id, driver_id, order_no, cargo_type, require_temp, plan_start_time, plan_end_time, actual_start_time, task_status, remark)
VALUES
    ('TK-20260531-001', 2, 1, 2, 'PO-20260531-001', '泰国山竹+龙宫果', 5.0, '2026-05-31 08:30:00', '2026-06-02 10:00:00', '2026-05-31 08:40:00', 1, '昆明→万象，中老铁路冷链');

-- 验证
SELECT id, task_no, cargo_type, task_status, plan_start_time, plan_end_time
FROM transport_task ORDER BY id DESC;

-- 补全新任务的字段
UPDATE transport_task
SET
    customs_driver_id = driver_id,
    customs_vehicle_id = vehicle_id,
    task_status = 1
WHERE id IN (9, 10);

-- 验证
SELECT * FROM transport_task WHERE id IN (9, 10);

-- 查看所有司机
SELECT id, driver_name, nationality, license_type FROM driver;

-- ==========================================
-- 1. 修改司机国籍（已有的境外司机保持，中国的分开）
-- ==========================================

-- 中国司机（境内）
UPDATE driver SET nationality = '中国' WHERE id IN (1, 2, 3, 4);

-- 泰国司机（境外）
UPDATE driver SET nationality = '泰国' WHERE id IN (5, 6);

-- 越南司机（境外）
UPDATE driver SET nationality = '越南' WHERE id IN (7, 8);

-- ==========================================
-- 2. 更新所有任务的境内外司机
-- ==========================================

-- 任务1-5、8：中国出发的任务，境内=中国司机，境外=泰国/越南司机
UPDATE transport_task SET driver_id = 1, customs_driver_id = 5 WHERE id = 1;   -- 境内张德胜, 境外刘建平(泰国)
UPDATE transport_task SET driver_id = 2, customs_driver_id = 7 WHERE id = 2;   -- 境内李国栋, 境外陈伟明(越南)
UPDATE transport_task SET driver_id = 3, customs_driver_id = 6 WHERE id = 3;   -- 境内王海峰, 境外马永强(泰国)
UPDATE transport_task SET driver_id = 4, customs_driver_id = 8 WHERE id = 4;   -- 境内赵明辉, 境外黄志强(越南)
UPDATE transport_task SET driver_id = 1, customs_driver_id = 5 WHERE id = 5;   -- 境内张德胜, 境外刘建平(泰国)

-- 任务6：越南线路
UPDATE transport_task SET driver_id = 2, customs_driver_id = 7 WHERE id = 6;   -- 境内李国栋, 境外陈伟明(越南)

-- 任务7：中老泰线路
UPDATE transport_task SET driver_id = 3, customs_driver_id = 6 WHERE id = 7;   -- 境内王海峰, 境外马永强(泰国)

-- 任务8：中泰线路
UPDATE transport_task SET driver_id = 4, customs_driver_id = 5 WHERE id = 8;   -- 境内赵明辉, 境外刘建平(泰国)

-- 任务9：昆明→成都（境内线，不需要境外司机）
UPDATE transport_task SET driver_id = 1, customs_driver_id = NULL WHERE id = 9;

-- 任务10：昆明→万象（境外线）
UPDATE transport_task SET driver_id = 2, customs_driver_id = 7 WHERE id = 10;  -- 境内李国栋, 境外陈伟明(越南)