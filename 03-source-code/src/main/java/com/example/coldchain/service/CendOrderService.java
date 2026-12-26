package com.example.coldchain.service;

import com.example.coldchain.pojo.PurchaseOrder;

/**
 * C 端下单业务（事务性：订单 + 明细同写）
 */
public interface CendOrderService {

    PurchaseOrder createCustomerOrder(Long customerId, Long goodsId, Long warehouseId, Double quantity);
}
