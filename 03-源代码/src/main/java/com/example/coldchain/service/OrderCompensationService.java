package com.example.coldchain.service;

/**
 * BUG-74/75/76/77：订单补偿类操作（拒单、超时关单）的原子编排。
 * 独立成 Service 避免 PurchaseOrderServiceImpl ↔ AutoDispatchServiceImpl 循环依赖。
 */
public interface OrderCompensationService {

    /**
     * BUG-75/76：供应商拒单的原子编排。
     * 顺序关键：先作废关联任务（此时订单仍为已确认状态1），再改订单为取消4，
     * 否则 cancelOrderCascade 会因订单已是4而拒绝，级联永远失败。
     * @return 被作废的关联任务数
     */
    int rejectOrderWithCascade(Long orderId, boolean paid, String reason);

    /**
     * BUG-77：超时关单 + 归还库存的原子编排。
     * 全量成功才提交；任一步失败整体回滚，不留"订单取消但库存未归还"的半状态。
     * @return 归还的商品件数；-1 表示并发下未命中（订单状态已变化）
     */
    int expireUnpaidWithStockRestore(Long orderId);

    /**
     * BUG-171：C 端客户取消订单 + 归还预扣库存的原子编排。
     * 取消状态更新与库存归还同一事务，避免“取消成功但库存未回补”的半状态。
     * @return 被作废的关联任务数
     */
    int cancelOrderWithStockRestore(Long orderId);
}
