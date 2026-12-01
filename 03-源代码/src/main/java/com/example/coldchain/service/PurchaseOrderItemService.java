package com.example.coldchain.service;

import com.example.coldchain.pojo.PurchaseOrderItem;
import java.util.List;

public interface PurchaseOrderItemService {
    List<PurchaseOrderItem> listAll();
    List<PurchaseOrderItem> listByOrderNo(String orderNo);
    int add(PurchaseOrderItem item);
    int deleteByOrderNo(String orderNo);

    /** G2：更新明细（数量/小计），按 id 定位 */
    int update(PurchaseOrderItem item);
}