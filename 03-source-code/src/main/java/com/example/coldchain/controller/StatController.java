package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.mapper.StatMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 统计接口（BUG-18 改造版）
 * 全部指标改为 SQL 聚合（StatMapper），不再全表拉取后内存计算
 */
@RestController
@RequestMapping("/stat")
public class StatController {

    @Autowired
    private StatMapper statMapper;

    /** PERF-02：/stat/all 为首页高频接口，5s TTL 缓存把每次 4 条 count(*) 降到每 5s 一次。
     *  CI 回归 TC-STAT-004：缓存必须在写操作后立即失效（见 CountCacheEvictInterceptor），
     *  否则新增/删除任务后看板 taskCount 最长 5s 与 DB 不一致，跨接口一致性用例必红。 */
    private static final long STAT_ALL_CACHE_TTL_MS = 5000L;
    private static volatile Map<String, Object> statAllCache;
    private static volatile long statAllCacheAt;

    /** 写操作后清空统计快照（供 CountCacheEvictInterceptor 调用） */
    public static void clearStatAllCache() {
        statAllCache = null;
        statAllCacheAt = 0L;
    }

    /**
     * 获取基础统计数据
     * @return 用户数、商品数、订单数、任务数
     */
    @GetMapping("/all")
    public Result<Map<String, Object>> statAll() {
        return Result.ok(new HashMap<>(getStatAllSnapshot()));
    }

    private Map<String, Object> getStatAllSnapshot() {
        Map<String, Object> cached = statAllCache;
        long now = System.currentTimeMillis();
        if (cached != null && now - statAllCacheAt < STAT_ALL_CACHE_TTL_MS) {
            return cached;
        }
        synchronized (this) {
            now = System.currentTimeMillis();
            cached = statAllCache;
            if (cached != null && now - statAllCacheAt < STAT_ALL_CACHE_TTL_MS) {
                return cached;
            }
            // 原写法 `statMapper.countX() != null ? statMapper.countX() : 0` 每个 count 调两次（每次请求 8 条 count 而非 4 条）
            Long userCount = statMapper.countUsers();
            Long goodsCount = statMapper.countGoods();
            Long orderCount = statMapper.countOrders();
            Long taskCount = statMapper.countTasks();
            Map<String, Object> map = new HashMap<>();
            map.put("userCount", userCount != null ? userCount : 0);
            map.put("goodsCount", goodsCount != null ? goodsCount : 0);
            map.put("orderCount", orderCount != null ? orderCount : 0);
            map.put("taskCount", taskCount != null ? taskCount : 0);
            statAllCache = map;
            statAllCacheAt = now;
            return map;
        }
    }

    /**
     * 获取订单趋势数据（按日期统计，SQL GROUP BY）
     * @return 日期列表和对应的订单数量
     */
    @GetMapping("/orderTrend")
    public Result<Map<String, Object>> getOrderTrend() {
        Map<String, Object> result = new HashMap<>();
        List<Map<String, Object>> rows = statMapper.orderTrend();

        // BUG-102：按天趋势必须连续。原实现只回「有订单的日期」，前端按数组末尾切 7 条，
        // 空单日会被跳过 → 图表 X 轴与实际日期错位、断档。这里补齐区间内的零值日期。
        java.util.Map<String, Long> byDate = new java.util.LinkedHashMap<>();
        if (rows != null) {
            for (Map<String, Object> row : rows) {
                byDate.put(String.valueOf(row.get("date")), ((Number) row.get("count")).longValue());
            }
        }

        java.time.LocalDate today = java.time.LocalDate.now();
        java.time.LocalDate earliest = today.minusDays(29);   // 默认覆盖近 30 天（week/month 视图够用）
        if (!byDate.isEmpty()) {
            java.time.LocalDate firstDataDate = java.time.LocalDate.parse(byDate.keySet().iterator().next());
            if (firstDataDate.isBefore(earliest)) {
                earliest = firstDataDate;
            }
        }

        List<String> dates = new ArrayList<>();
        List<Long> counts = new ArrayList<>();
        for (java.time.LocalDate d = earliest; !d.isAfter(today); d = d.plusDays(1)) {
            String key = d.toString();
            dates.add(key);
            counts.add(byDate.getOrDefault(key, 0L));
        }

        result.put("dates", dates);
        result.put("counts", counts);
        return Result.ok(result);
    }

    /**
     * 获取货物类型分布数据（按类别统计，SQL GROUP BY）
     * @return 类别列表和对应的数量
     */
    @GetMapping("/goodsDistribution")
    public Result<Map<String, Object>> getGoodsDistribution() {
        Map<String, Object> result = new HashMap<>();
        List<Map<String, Object>> rows = statMapper.goodsDistribution();

        List<String> categories = new ArrayList<>();
        List<Long> values = new ArrayList<>();
        if (rows != null) {
            for (Map<String, Object> row : rows) {
                categories.add(String.valueOf(row.get("category")));
                values.add(((Number) row.get("count")).longValue());
            }
        }
        result.put("categories", categories);
        result.put("values", values);
        return Result.ok(result);
    }

    /**
     * 获取仪表盘统计数据（今日订单、任务完成率、温控异常、在途车辆）
     * @return 仪表盘四项核心指标及变化率
     */
    @GetMapping("/dashboard")
    public Result<Map<String, Object>> getDashboardStats(@RequestParam(defaultValue = "today") String range) {
        Map<String, Object> result = new HashMap<>();

        LocalDate today = LocalDate.now();
        final LocalDate startDate;
        switch (range) {
            case "week":
                startDate = today.minusDays(6);
                break;
            case "month":
                startDate = today.minusDays(29);
                break;
            default:
                startDate = today;
        }

        // 当前周期 [startDate 0点, today+1 0点)
        LocalDateTime periodStart = startDate.atStartOfDay();
        LocalDateTime periodEnd = today.plusDays(1).atStartOfDay();
        // 上一周期（等长前移）
        long daysDiff = java.time.temporal.ChronoUnit.DAYS.between(startDate, today) + 1;
        LocalDateTime prevStart = startDate.minusDays(daysDiff).atStartOfDay();
        LocalDateTime prevEnd = periodStart;

        // 1. 订单数及变化率
        long currentOrders = statMapper.countOrdersBetween(periodStart, periodEnd);
        long previousOrders = statMapper.countOrdersBetween(prevStart, prevEnd);
        result.put("todayOrders", currentOrders);
        result.put("ordersChange", calculateChangeRate(currentOrders, previousOrders));

        // 2. 任务完成率及变化率
        Map<String, Object> currentStat = statMapper.taskCompletionBetween(periodStart, periodEnd);
        Map<String, Object> previousStat = statMapper.taskCompletionBetween(prevStart, prevEnd);
        double currentCompletionRate = completionRate(currentStat);
        double previousCompletionRate = completionRate(previousStat);
        result.put("completionRate", Math.round(currentCompletionRate * 10) / 10.0);
        result.put("completionChange", calculateChangeRate(currentCompletionRate, previousCompletionRate));

        // 3. 温控异常数及变化率
        long currentAbnormal = statMapper.countAbnormalTempBetween(periodStart, periodEnd);
        long previousAbnormal = statMapper.countAbnormalTempBetween(prevStart, prevEnd);
        result.put("tempAbnormal", currentAbnormal);
        result.put("tempChange", calculateChangeRate(currentAbnormal, previousAbnormal));

        // 4. 在途车辆数（当前状态，不受日期范围影响）
        Long enRoute = statMapper.countVehiclesByStatus(1);
        result.put("enRouteVehicles", enRoute != null ? enRoute : 0);
        result.put("vehiclesChange", 0.0);

        return Result.ok(result);
    }

    /** {total, completed} → 完成率（百分比，口径与旧版一致） */
    private double completionRate(Map<String, Object> stat) {
        if (stat == null) {
            return 0.0;
        }
        long total = stat.get("total") != null ? ((Number) stat.get("total")).longValue() : 0;
        long completed = stat.get("completed") != null ? ((Number) stat.get("completed")).longValue() : 0;
        return total > 0 ? (double) completed / total * 100 : 0.0;
    }

    private double calculateChangeRate(double current, double previous) {
        if (previous == 0) {
            return current > 0 ? 100.0 : 0.0;
        }
        return Math.round(((current - previous) / previous) * 1000) / 10.0;
    }
}
