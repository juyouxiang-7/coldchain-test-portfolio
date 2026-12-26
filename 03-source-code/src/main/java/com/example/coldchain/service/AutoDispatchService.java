package com.example.coldchain.service;

/**
 * 订单确认自动排运输任务
 * 触发：B 端将采购订单从「0-待确认」确认为「1-已确认」时自动执行
 */
public interface AutoDispatchService {

    /**
     * 确认订单并自动创建运输任务（同事务）
     *
     * @param orderId 采购订单 ID
     * @return 创建的运输任务（含 taskNo）
     * @throws IllegalStateException 资源不满足（无启用路线/合适车辆/在岗司机）或状态不允许
     */
    com.example.coldchain.pojo.TransportTask confirmOrderAutoTask(Long orderId);

    /**
     * 取消订单并联动取消关联运输任务（同事务）
     * 任务状态：待出发/运输中 → 已取消
     *
     * @param orderId 采购订单 ID
     * @return 被联动取消的任务数
     * @throws IllegalStateException 订单不存在或已是取消状态
     */
    int cancelOrderCascade(Long orderId);

    /**
     * 确保订单存在报关单（幂等：已有则跳过）
     * 场景：确认订单时自动预生成；任务出发时兜底补建（防历史任务缺失）
     *
     * @param orderNo 采购订单号
     */
    void ensureDeclaration(String orderNo);
}
