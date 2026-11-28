package com.example.coldchain.mapper;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;

/**
 * 统计专用聚合查询（BUG-18：替代全表拉取后内存聚合）
 * 只返回标量/分组结果，不物化全表记录
 */
@Mapper
public interface StatMapper {

    Long countUsers();

    Long countGoods();

    Long countOrders();

    Long countTasks();

    Long countVehiclesByStatus(@Param("status") int status);

    /** 按日期统计订单数：返回 [{date: 'yyyy-MM-dd', count: n}] */
    List<Map<String, Object>> orderTrend();

    /** 按商品类别统计：返回 [{category: xxx, count: n}] */
    List<Map<String, Object>> goodsDistribution();

    long countOrdersBetween(@Param("start") LocalDateTime start, @Param("end") LocalDateTime end);

    /** 任务完成统计：返回 {total: n, completed: m} */
    Map<String, Object> taskCompletionBetween(@Param("start") LocalDateTime start, @Param("end") LocalDateTime end);

    long countAbnormalTempBetween(@Param("start") LocalDateTime start, @Param("end") LocalDateTime end);
}
