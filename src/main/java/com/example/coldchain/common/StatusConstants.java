package com.example.coldchain.common;

/**
 * 业务状态常量
 * 消除散落在 Controller 中的魔法数字
 */
public final class StatusConstants {

    private StatusConstants() {
    }

    /** 运输任务状态 */
    public static final int TASK_CREATED = 0;      // 待执行
    public static final int TASK_IN_TRANSIT = 1;   // 运输中
    public static final int TASK_COMPLETED = 2;    // 已完成
    public static final int TASK_CANCELLED = 3;    // 已取消

    /** 温控状态 */
    public static final int TEMP_ABNORMAL = 0;     // 异常
    public static final int TEMP_NORMAL = 1;       // 正常

    /** 车辆状态 */
    public static final int VEHICLE_IDLE = 0;      // 空闲
    public static final int VEHICLE_EN_ROUTE = 1;  // 在途

    /** 默认角色与状态 */
    public static final long DEFAULT_ROLE_VIEWER = 3L;   // 只读查看员
    public static final int DEFAULT_USER_STATUS = 1;     // 启用

    /** 超级管理员角色（BUG-132：权限拦截器与用户危险操作保护共用同一事实源） */
    public static final long ROLE_ADMIN_ID = 1L;

    /** 轨迹节点类型 */
    public static final String NODE_CUSTOMS = "customs";     // 口岸
    public static final String NODE_DELIVERY = "delivery";   // 销地仓
    public static final String NODE_WAREHOUSE = "warehouse"; // 冷链中心/集货点
    public static final String NODE_TRANSPORT = "transport"; // 运输途中

    /** 司机状态（合法口径，前端徽标映射同源） */
    public static final String DRIVER_ACTIVE = "active";    // 在职（可接单/可绑车）
    public static final String DRIVER_REST = "rest";        // 休息中
    public static final String DRIVER_LEAVE = "leave";      // 休假
    public static final String DRIVER_OFF = "off";          // 已离职

    /**
     * 司机状态归一化（BUG-65）：兼容存量数字口径 '1'→active、'0'→off。
     * 所有司机状态的业务判断必须经此方法，禁止直接字符串比较。
     */
    public static String normalizeDriverStatus(String status) {
        if (status == null) {
            return null;
        }
        switch (status.trim()) {
            case "1":
                return DRIVER_ACTIVE;
            case "0":
                return DRIVER_OFF;
            default:
                return status.trim();
        }
    }

    /** 司机是否在职可接单（绑定车辆/自动调度共用口径） */
    public static boolean isActiveDriver(String status) {
        return DRIVER_ACTIVE.equals(normalizeDriverStatus(status));
    }
}
