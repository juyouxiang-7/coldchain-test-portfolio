package com.example.coldchain.service;

import java.math.BigDecimal;

/**
 * RQ-01：订单金额口径统一。
 * 约定：订单总额 = Σ 明细小计（价格快照落在 purchase_order_item.unit_price / subtotal），
 * 订单表 total_amount 只是聚合结果的缓存，任何入口都不接收外部传入的金额。
 */
public interface OrderAmountService {

    /** 纯计算：按订单明细汇总总额，不写库；无明细返回 0.00 */
    BigDecimal calcTotal(String orderNo);

    /** 按明细重算并写回订单 total_amount；订单不存在返回 null */
    BigDecimal recalcTotal(String orderNo);
}
