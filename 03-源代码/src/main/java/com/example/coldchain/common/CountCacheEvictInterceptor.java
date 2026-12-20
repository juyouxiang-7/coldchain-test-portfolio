package com.example.coldchain.common;

import com.example.coldchain.controller.StatController;
import com.example.coldchain.service.impl.PurchaseOrderServiceImpl;
import org.apache.ibatis.executor.Executor;
import org.apache.ibatis.mapping.MappedStatement;
import org.apache.ibatis.plugin.Interceptor;
import org.apache.ibatis.plugin.Intercepts;
import org.apache.ibatis.plugin.Invocation;
import org.apache.ibatis.plugin.Signature;
import org.springframework.stereotype.Component;

/**
 * PERF-02/03 计数缓存的写失效（修复 CI 回归 TC-STAT-004）。
 *
 * 背景：/stat/all 的 4 个 count(*) 与分页 total 各加了 5s TTL 缓存，压测容量从 1.08k 提到 6.1k；
 * 但缓存未在写操作后失效 → 新增/删除订单或任务后，接口返回的 taskCount/total 最长 5s 还是旧值，
 * CI 204 条里的跨接口一致性用例 TC-STAT-004（API 与 DB 交叉比对）因此从 2026-12-17 起稳定失败
 * （$.data.taskCount=14，DB=17）。
 *
 * 处理：只在「影响被计数表」的 MyBatis 写语句成功后清缓存；读路径与 5s 缓存的抗压收益保持不变。
 * 覆盖的表（与 StatMapper.count* / PurchaseOrderMapper.countQuery 口径一致）：
 *   sys_user、goods、purchase_order（含明细表联动更新）、transport_task。
 */
@Component
@Intercepts(@Signature(type = Executor.class, method = "update", args = {MappedStatement.class, Object.class}))
public class CountCacheEvictInterceptor implements Interceptor {

    /** MappedStatement id 形如 com.example.coldchain.mapper.XxxMapper.insert，按 ".<Mapper>." 匹配命名空间 */
    private static final String[] COUNTED_MAPPER_NS = {
            ".SysUserMapper.",
            ".GoodsMapper.",
            ".PurchaseOrderMapper.",
            ".PurchaseOrderItemMapper.",
            ".TransportTaskMapper."
    };

    @Override
    public Object intercept(Invocation invocation) throws Throwable {
        Object result = invocation.proceed();
        MappedStatement ms = (MappedStatement) invocation.getArgs()[0];
        if (shouldEvict(ms.getId())) {
            StatController.clearStatAllCache();
            PurchaseOrderServiceImpl.clearCountCache();
        }
        return result;
    }

    /** 该 MappedStatement（写语句）是否影响被计数表；抽成 public 便于白盒单测锁定映射清单 */
    public static boolean shouldEvict(String mappedStatementId) {
        for (String ns : COUNTED_MAPPER_NS) {
            if (mappedStatementId.contains(ns)) {
                return true;
            }
        }
        return false;
    }
}
