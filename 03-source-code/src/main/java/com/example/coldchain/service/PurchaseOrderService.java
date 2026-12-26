package com.example.coldchain.service;

import com.example.coldchain.pojo.PurchaseOrder;
import java.util.List;

public interface PurchaseOrderService {
    List<PurchaseOrder> listAll();

    /** RQ-04 A：服务端分页（返回 {total, page, size, pages, list}） */
    java.util.Map<String, Object> page(String keyword, Integer status, int page, int size);

    /** F3：按归属供应商查询，orderStatus 为空返回全部 */
    List<PurchaseOrder> listBySupplierId(Long supplierId, Integer orderStatus);

    /** G1：原子超时关单（仅未支付待确认订单命中），返回 0 = 状态已变化 */
    int expireUnpaid(Long id);
    PurchaseOrder getById(Long id);
    PurchaseOrder getByOrderNo(String orderNo);

    List<PurchaseOrder> listByCustomerId(Long customerId);
    int add(PurchaseOrder purchaseOrder);
    int update(PurchaseOrder purchaseOrder);
    int delete(Long id);
}