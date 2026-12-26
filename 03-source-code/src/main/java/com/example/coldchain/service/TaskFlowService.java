package com.example.coldchain.service;

import com.example.coldchain.pojo.TransportTask;

/**
 * 任务流转（B端更新与司机端操作共用）
 * F1 缺陷修复：状态落库 + 全部联动收进同一事务，保证「任务状态 / 订单状态 / 首条温控 / 报关单」一致
 */
public interface TaskFlowService {

    /**
     * 任务状态流转（事务内完成状态落库与联动）
     *
     * @param updatePayload 本次的更新载荷（选择性更新，仅非空字段落库）
     * @param current       当前任务（需含联表字段：taskNo/vehiclePlateNo/orderNo 等）
     * @param toStatus      目标状态（null 时视为维持当前状态，仅更新业务字段）
     */
    void transitionTask(TransportTask updatePayload, TransportTask current, Integer toStatus);
}
