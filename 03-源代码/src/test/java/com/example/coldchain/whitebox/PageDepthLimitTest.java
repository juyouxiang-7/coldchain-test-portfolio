package com.example.coldchain.whitebox;

import com.example.coldchain.mapper.PurchaseOrderMapper;
import com.example.coldchain.service.impl.PurchaseOrderServiceImpl;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.util.Collections;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.Mockito.*;

/**
 * 白盒单测 · PERF-03 方案A 分页深度上限
 * 规则：归一化（page>=1、size 1~200）之后 page*size <= 10000 允许，超限 400 文案拒绝；
 * 返回体带 maxPage（当前 size 下最大合法页码）；用 long 比较防 p 极大时溢出绕过。
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("白盒-PERF-03 分页深度上限")
class PageDepthLimitTest {

    @Mock private PurchaseOrderMapper purchaseOrderMapper;
    @InjectMocks private PurchaseOrderServiceImpl service;

    @BeforeEach
    void setUp() {
        PurchaseOrderServiceImpl.clearCountCache();
    }

    @Test
    @DisplayName("边界允许：page=500,size=20 → 允许（offset=9980, maxPage=500）")
    void page500Size20_allowed() {
        when(purchaseOrderMapper.countQuery(any(), any())).thenReturn(100000);
        when(purchaseOrderMapper.pageQuery(any(), any(), anyInt(), anyInt()))
                .thenReturn(Collections.emptyList());

        Map<String, Object> data = service.page(null, null, 500, 20);

        assertEquals(500, data.get("page"));
        assertEquals(20, data.get("size"));
        assertEquals(500, data.get("maxPage"));
        verify(purchaseOrderMapper).pageQuery(null, null, 9980, 20);
    }

    @Test
    @DisplayName("超限拒绝：page=501,size=20 → 400 文案，且不查库")
    void page501Size20_rejected() {
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> service.page(null, null, 501, 20));

        assertTrue(e.getMessage().contains("最多可翻至第 500 页"), e.getMessage());
        assertTrue(e.getMessage().contains("10000"), e.getMessage());
        assertTrue(e.getMessage().contains("筛选"), e.getMessage());
        verifyNoInteractions(purchaseOrderMapper);
    }

    @Test
    @DisplayName("size=200 时上限随之为 50 页：50 允许 / 51 拒绝")
    void size200_boundaryIs50() {
        when(purchaseOrderMapper.countQuery(any(), any())).thenReturn(100000);
        when(purchaseOrderMapper.pageQuery(any(), any(), anyInt(), anyInt()))
                .thenReturn(Collections.emptyList());

        Map<String, Object> ok = service.page(null, null, 50, 200);
        assertEquals(50, ok.get("maxPage"));
        verify(purchaseOrderMapper).pageQuery(null, null, 9800, 200);

        IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
                () -> service.page(null, null, 51, 200));
        assertTrue(e.getMessage().contains("最多可翻至第 50 页"), e.getMessage());
    }

    @Test
    @DisplayName("归一化后判断：size=99999 先钳到 200（page=1 允许）；极大 page 用 long 不被溢出绕过")
    void normalizeBeforeCheck_andOverflowGuard() {
        when(purchaseOrderMapper.countQuery(any(), any())).thenReturn(100000);
        when(purchaseOrderMapper.pageQuery(any(), any(), anyInt(), anyInt()))
                .thenReturn(Collections.emptyList());

        Map<String, Object> ok = service.page(null, null, 1, 99999);
        assertEquals(200, ok.get("size"));
        assertEquals(50, ok.get("maxPage"));

        assertThrows(IllegalArgumentException.class,
                () -> service.page(null, null, Integer.MAX_VALUE, 200));
        // size=0 归一为 20，不影响边界
        Map<String, Object> zeroSize = service.page(null, null, 500, 0);
        assertEquals(20, zeroSize.get("size"));
    }
}
