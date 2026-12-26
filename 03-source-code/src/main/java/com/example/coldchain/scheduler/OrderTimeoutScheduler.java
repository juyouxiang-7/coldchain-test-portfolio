package com.example.coldchain.scheduler;

import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.service.OrderCompensationService;
import com.example.coldchain.service.PurchaseOrderService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;
import java.util.List;

/**
 * G1 订单支付超时自动关单（每分钟扫描）
 * 规则：待确认(order_status=0)且未支付(payment_status=0)的订单，
 * 下单超过超时阈值（默认 15 分钟）→ 原子取消 + 归还库存。
 * 并发保证：expireUnpaid 条件更新，支付/确认等并发操作互斥，仅一方生效。
 */
@Component
public class OrderTimeoutScheduler {

    private static final Logger log = LoggerFactory.getLogger(OrderTimeoutScheduler.class);

    @Value("${coldchain.order-timeout.minutes:15}")
    private int timeoutMinutes;

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    /** BUG-77：关单+库存归还原子编排 */
    @Autowired
    private OrderCompensationService orderCompensationService;

    @Scheduled(fixedDelay = 60_000, initialDelay = 30_000)
    public void scan() {
        try {
            LocalDateTime deadline = LocalDateTime.now().minusMinutes(timeoutMinutes);
            List<PurchaseOrder> orders = purchaseOrderService.listAll();
            int expired = 0;
            for (PurchaseOrder o : orders) {
                if (o.getOrderStatus() == null || o.getOrderStatus() != 0
                        || (o.getPaymentStatus() != null && o.getPaymentStatus() != 0)
                        || o.getOrderTime() == null || o.getOrderTime().isAfter(deadline)) {
                    continue;
                }
                // BUG-77：关单+库存归还在单事务内完成；任一步失败整体回滚，不留半状态
                int restored = orderCompensationService.expireUnpaidWithStockRestore(o.getId());
                if (restored < 0) {
                    continue; // 并发下另一方已生效，未命中
                }
                expired++;
                log.info("[订单超时] 订单 {} 下单超 {} 分钟未支付，已自动取消并归还 {} 件库存",
                        o.getOrderNo(), timeoutMinutes, restored);
            }
            if (expired > 0) {
                log.info("[订单超时] 本轮自动关闭 {} 个超时未支付订单", expired);
            }
        } catch (Exception e) {
            log.error("[订单超时] 扫描失败：{}", e.getMessage(), e);
        }
    }
}
