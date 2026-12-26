package com.example.coldchain.whitebox;

import com.example.coldchain.common.CountCacheEvictInterceptor;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * TC-STAT-004 修复的护栏：计数缓存的写失效只在这些 mapper 上触发。
 * 若有人新增了影响 sys_user / goods / purchase_order / transport_task 的 mapper，
 * 记得同步 COUNTED_MAPPER_NS，否则看板计数会重新出现 5s 滞后。
 */
class CountCacheEvictInterceptorTest {

    @Test
    void evictsOnCountedTableWrites() {
        assertTrue(CountCacheEvictInterceptor.shouldEvict("com.example.coldchain.mapper.SysUserMapper.insert"));
        assertTrue(CountCacheEvictInterceptor.shouldEvict("com.example.coldchain.mapper.GoodsMapper.deleteById"));
        assertTrue(CountCacheEvictInterceptor.shouldEvict("com.example.coldchain.mapper.PurchaseOrderMapper.update"));
        assertTrue(CountCacheEvictInterceptor.shouldEvict("com.example.coldchain.mapper.PurchaseOrderItemMapper.insertBatch"));
        assertTrue(CountCacheEvictInterceptor.shouldEvict("com.example.coldchain.mapper.TransportTaskMapper.insert"));
    }

    @Test
    void ignoresUnrelatedTables() {
        // 本拦截器只挂在 Executor.update（写语句）上；这里锁「不被计数的表不触发清缓存」
        assertFalse(CountCacheEvictInterceptor.shouldEvict("com.example.coldchain.mapper.CustomsDeclarationMapper.insert"));
        assertFalse(CountCacheEvictInterceptor.shouldEvict("com.example.coldchain.mapper.StatMapper.countTasks"));
        assertFalse(CountCacheEvictInterceptor.shouldEvict("com.example.coldchain.mapper.VehicleMapper.update"));
    }
}
