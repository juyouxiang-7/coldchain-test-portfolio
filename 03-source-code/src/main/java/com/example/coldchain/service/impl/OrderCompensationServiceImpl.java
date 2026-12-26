package com.example.coldchain.service.impl;

import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.PurchaseOrderItem;
import com.example.coldchain.service.AutoDispatchService;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.OrderCompensationService;
import com.example.coldchain.service.PurchaseOrderItemService;
import com.example.coldchain.service.PurchaseOrderService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

/**
 * BUG-75/76/77：订单补偿操作原子化。
 */
@Service
public class OrderCompensationServiceImpl implements OrderCompensationService {

    private static final Logger log = LoggerFactory.getLogger(OrderCompensationServiceImpl.class);

    @Autowired private PurchaseOrderService purchaseOrderService;
    @Autowired private PurchaseOrderItemService purchaseOrderItemService;
    @Autowired private GoodsService goodsService;
    @Autowired private AutoDispatchService autoDispatchService;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int rejectOrderWithCascade(Long orderId, boolean paid, String reason) {
        PurchaseOrder order = purchaseOrderService.getById(orderId);
        if (order == null) {
            throw new IllegalStateException("订单不存在：" + orderId);
        }
        if (order.getOrderStatus() == null || order.getOrderStatus() != 1) {
            throw new IllegalStateException("仅已确认订单可拒单");
        }

        // BUG-75 核心修复：先作废任务。cancelOrderCascade 内部已把订单改为取消4并退款，
        // 且其前置条件要求订单仍为状态1，所以必须在改订单状态之前调用。
        int cancelledTasks = autoDispatchService.cancelOrderCascade(orderId);

        // cascade 已完成状态4+退款，这里只补拒单原因；整段同事务，任一步失败全回滚
        PurchaseOrder upd = new PurchaseOrder();
        upd.setId(orderId);
        String suffix = (paid ? "；已自动退款" : "") + "；拒单原因：" + reason;
        upd.setRemark((order.getRemark() != null ? order.getRemark() : "") + suffix);
        if (purchaseOrderService.update(upd) <= 0) {
            throw new IllegalStateException("拒单失败：订单备注更新未生效");
        }

        // 归还库存；异常不再吞掉，整体回滚
        restoreStock(order);

        log.info("[拒单] 订单 {} 已取消，{} 个关联任务作废，库存已归还", order.getOrderNo(), cancelledTasks);
        return cancelledTasks;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int expireUnpaidWithStockRestore(Long orderId) {
        // 条件更新仍保留：并发下仅一方命中，返回 0 说明另一方已生效
        if (purchaseOrderService.expireUnpaid(orderId) <= 0) {
            return -1; // 并发下另一方已生效，未命中；区别于"命中但无库存明细"(0)
        }
        PurchaseOrder order = purchaseOrderService.getById(orderId);
        if (order == null) {
            throw new IllegalStateException("超时订单读取失败：" + orderId);
        }
        int restored = restoreStock(order);
        log.info("[订单超时] 订单 {} 已自动取消并归还 {} 件库存", order.getOrderNo(), restored);
        return restored;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int cancelOrderWithStockRestore(Long orderId) {
        int cancelledTasks = autoDispatchService.cancelOrderCascade(orderId);
        PurchaseOrder order = purchaseOrderService.getById(orderId);
        if (order == null) {
            throw new IllegalStateException("订单读取失败：" + orderId);
        }
        int restored = restoreStock(order);
        log.info("[客户取消] 订单 {} 已取消，{} 个关联任务作废，归还 {} 件库存",
                order.getOrderNo(), cancelledTasks, restored);
        return cancelledTasks;
    }

    /** 按明细件数归还库存；返回归还件数 */
    private int restoreStock(PurchaseOrder order) {
        // R4/BUG-103：只有 C 端下单会预扣库存（CendOrderServiceImpl 原子扣减）；
        // B 端 purchase/add + item/add 只登记明细、不扣库存。无条件归还会把从未扣过的数量加回去，
        // 实测「B 端 3 件订单被拒 → 库存 500→503」虚增。故仅对 C 端订单归还。
        if (order.getCustomerId() == null) {
            return 0;
        }
        int total = 0;
        List<PurchaseOrderItem> items = purchaseOrderItemService.listByOrderNo(order.getOrderNo());
        if (items == null) {
            return 0;
        }
        for (PurchaseOrderItem it : items) {
            if (it.getGoodsId() != null && it.getGoodsNum() != null) {
                int qty = it.getGoodsNum().intValue();
                if (qty > 0) {
                    goodsService.restoreStock(it.getGoodsId(), qty);
                    total += qty;
                }
            }
        }
        return total;
    }
}
