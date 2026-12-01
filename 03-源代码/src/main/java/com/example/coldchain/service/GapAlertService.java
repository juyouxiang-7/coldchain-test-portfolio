package com.example.coldchain.service;

import java.time.LocalDateTime;

/**
 * G6 温控断档自动告警
 * 断档定义：运输中任务自「出发时间或最后一条温控记录」起，超过阈值时长无新温控数据。
 */
public interface GapAlertService {

    /** 断档异常类型（区别于温度越界） */
    String GAP_TYPE = "温控断档";

    /**
     * 判断任务当前是否处于断档状态（看板标记用，实时计算）
     * 仅运输中任务参与判定；已完成/已取消恒为 false
     */
    boolean isGap(Long taskId, String taskNo, LocalDateTime actualStartTime);

    /**
     * 扫描全部运输中任务，断档且无未处理断档单的任务自动生成异常单
     * 由 @Scheduled 定时调用；同一任务已有未处理「温控断档」单时不重复生成
     */
    void scanAndAlert();
}
