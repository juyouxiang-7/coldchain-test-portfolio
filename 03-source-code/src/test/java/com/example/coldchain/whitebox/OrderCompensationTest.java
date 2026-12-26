package com.example.coldchain.whitebox;

import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.service.AutoDispatchService;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.PurchaseOrderItemService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.service.impl.OrderCompensationServiceImpl;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.InOrder;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.Mockito;

import java.util.Collections;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

/**
 * 白盒单测 · BUG-75/76/77 订单补偿原子编排
 * 重点验证：拒单时 cascade 必须在订单状态变更为4之前调用（否则 cascade 前置校验失败）
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("白盒-订单补偿原子编排")
class OrderCompensationTest {

    @Mock private PurchaseOrderService purchaseOrderService;
    @Mock private PurchaseOrderItemService purchaseOrderItemService;
    @Mock private GoodsService goodsService;
    @Mock private AutoDispatchService autoDispatchService;
    @InjectMocks private OrderCompensationServiceImpl service;

    private PurchaseOrder order;

    @BeforeEach
    void setUp() {
        order = new PurchaseOrder();
        order.setId(1L);
        order.setOrderNo("PO-TEST-001");
        order.setOrderStatus(1); // 已确认
        order.setPaymentStatus(1); // 已支付
        Mockito.lenient().when(purchaseOrderService.getById(1L)).thenReturn(order);
        Mockito.lenient().when(purchaseOrderService.update(any())).thenReturn(1);
        Mockito.lenient().when(purchaseOrderItemService.listByOrderNo("PO-TEST-001"))
                .thenReturn(Collections.emptyList());
    }

    @Test
    @DisplayName("BUG-75: cascade在订单状态更新之前调用")
    void reject_cascadesBeforeStatusUpdate() {
        when(autoDispatchService.cancelOrderCascade(1L)).thenReturn(2);
        int cancelled = service.rejectOrderWithCascade(1L, true, "测试拒单");
        assertEquals(2, cancelled);
        // 关键顺序断言：cascade 必须先于订单 update
        InOrder inOrder = inOrder(autoDispatchService, purchaseOrderService);
        inOrder.verify(autoDispatchService).cancelOrderCascade(1L);
        inOrder.verify(purchaseOrderService).update(any(PurchaseOrder.class));
    }

    @Test
    @DisplayName("BUG-75: 非已确认订单拒单被拒,不调cascade")
    void reject_onlyConfirmedOrder() {
        order.setOrderStatus(0);
        assertThrows(IllegalStateException.class,
                () -> service.rejectOrderWithCascade(1L, true, "x"));
        verify(autoDispatchService, never()).cancelOrderCascade(any());
    }

    @Test
    @DisplayName("BUG-76: cascade抛异常时向外传播(不吞)")
    void reject_cascadeExceptionPropagates() {
        when(autoDispatchService.cancelOrderCascade(1L))
                .thenThrow(new IllegalStateException("级联失败"));
        assertThrows(IllegalStateException.class,
                () -> service.rejectOrderWithCascade(1L, true, "x"));
        verify(purchaseOrderService, never()).update(any());
    }

    @Test
    @DisplayName("BUG-77: 超时关单命中后归还库存（仅 C 端订单会预扣库存）")
    void expireRestoresStock() {
        when(purchaseOrderService.expireUnpaid(1L)).thenReturn(1);
        // R4/BUG-103：restoreStock 只对 C 端订单生效（B 端建单不扣库存，归还会导致虚增）
        com.example.coldchain.pojo.PurchaseOrder order = new com.example.coldchain.pojo.PurchaseOrder();
        order.setId(1L);
        order.setOrderNo("PO-TEST-001");
        order.setCustomerId(2L);
        when(purchaseOrderService.getById(1L)).thenReturn(order);
        com.example.coldchain.pojo.PurchaseOrderItem item = new com.example.coldchain.pojo.PurchaseOrderItem();
        item.setGoodsId(10L);
        item.setGoodsNum(java.math.BigDecimal.valueOf(3));
        when(purchaseOrderItemService.listByOrderNo("PO-TEST-001"))
                .thenReturn(Collections.singletonList(item));
        int restored = service.expireUnpaidWithStockRestore(1L);
        assertEquals(3, restored);
        verify(goodsService).restoreStock(10L, 3);
    }

    @Test
    @DisplayName("BUG-77: 并发未命中返回-1且不还库存")
    void expireConcurrentMissReturnsMinusOne() {
        when(purchaseOrderService.expireUnpaid(1L)).thenReturn(0);
        assertEquals(-1, service.expireUnpaidWithStockRestore(1L));
        verify(goodsService, never()).restoreStock(any(), anyInt());
    }
}
