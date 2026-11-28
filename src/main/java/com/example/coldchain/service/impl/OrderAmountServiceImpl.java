package com.example.coldchain.service.impl;

import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.PurchaseOrderItem;
import com.example.coldchain.service.OrderAmountService;
import com.example.coldchain.service.PurchaseOrderItemService;
import com.example.coldchain.service.PurchaseOrderService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;

/**
 * RQ-01：订单总额聚合实现。
 * 只依赖 Mapper 层的既有 Service，不反向引用任何调用方，避免循环依赖。
 */
@Service
public class OrderAmountServiceImpl implements OrderAmountService {

    private static final Logger log = LoggerFactory.getLogger(OrderAmountServiceImpl.class);

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private PurchaseOrderItemService purchaseOrderItemService;

    @Override
    public BigDecimal calcTotal(String orderNo) {
        BigDecimal total = BigDecimal.ZERO;
        List<PurchaseOrderItem> items = purchaseOrderItemService.listByOrderNo(orderNo);
        if (items != null) {
            for (PurchaseOrderItem it : items) {
                BigDecimal sub = it.getSubtotal();
                // 明细小计缺失时用「单价 × 数量」兜底，避免历史脏行让总额凭空变小
                if (sub == null && it.getUnitPrice() != null && it.getGoodsNum() != null) {
                    sub = it.getUnitPrice().multiply(it.getGoodsNum());
                }
                if (sub != null) {
                    total = total.add(sub);
                }
            }
        }
        return total.setScale(2, RoundingMode.HALF_UP);
    }

    @Override
    public BigDecimal recalcTotal(String orderNo) {
        PurchaseOrder order = purchaseOrderService.getByOrderNo(orderNo);
        if (order == null) {
            log.warn("[金额聚合] 订单 {} 不存在，跳过重算", orderNo);
            return null;
        }
        BigDecimal total = calcTotal(orderNo);
        PurchaseOrder upd = new PurchaseOrder();
        upd.setId(order.getId());
        upd.setTotalAmount(total);
        if (purchaseOrderService.update(upd) <= 0) {
            throw new IllegalStateException("订单总额更新失败：" + orderNo);
        }
        log.info("[金额聚合] 订单 {} 总额已按明细重算为 {}", orderNo, total);
        return total;
    }
}
