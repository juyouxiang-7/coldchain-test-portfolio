package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.PurchaseOrderMapper;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.service.PurchaseOrderService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class PurchaseOrderServiceImpl implements PurchaseOrderService {

    @Autowired
    private PurchaseOrderMapper purchaseOrderMapper;

    @Override
    public List<PurchaseOrder> listAll() {
        return purchaseOrderMapper.listAll();
    }

    @Override
    public java.util.Map<String, Object> page(String keyword, Integer status, int page, int size) {
        // 参数防御：page>=1、size 限定 1~200（防止全量拉取绕过分页）
        int p = page < 1 ? 1 : page;
        int s = size < 1 ? 20 : Math.min(size, 200);
        int total = purchaseOrderMapper.countQuery(keyword, status);
        java.util.List<com.example.coldchain.pojo.PurchaseOrder> list =
                purchaseOrderMapper.pageQuery(keyword, status, (p - 1) * s, s);
        java.util.Map<String, Object> data = new java.util.LinkedHashMap<>();
        data.put("total", total);
        data.put("page", p);
        data.put("size", s);
        data.put("pages", (total + s - 1) / s);
        data.put("list", list);
        return data;
    }

    @Override
    public List<PurchaseOrder> listBySupplierId(Long supplierId, Integer orderStatus) {
        return purchaseOrderMapper.listBySupplierId(supplierId, orderStatus);
    }

    @Override
    public int expireUnpaid(Long id) {
        return purchaseOrderMapper.expireUnpaid(id);
    }

    @Override
    public PurchaseOrder getById(Long id) {
        return purchaseOrderMapper.getById(id);
    }

    @Override
    public PurchaseOrder getByOrderNo(String orderNo) {
        return purchaseOrderMapper.getByOrderNo(orderNo);
    }

    @Override
    public List<PurchaseOrder> listByCustomerId(Long customerId) {
        return purchaseOrderMapper.listByCustomerId(customerId);
    }

    @Override
    public int add(PurchaseOrder purchaseOrder) {
        return purchaseOrderMapper.insert(purchaseOrder);
    }

    @Override
    public int update(PurchaseOrder purchaseOrder) {
        return purchaseOrderMapper.update(purchaseOrder);
    }

    @Override
    public int delete(Long id) {
        // BUG-114：purchase_order_item.order_no 与订单是逻辑关联（无 DB 外键），
        // 原实现直接删订单 → 明细成孤儿（金额、溯源全部悬空）。删除前必须校验明细。
        PurchaseOrder order = purchaseOrderMapper.getById(id);
        if (order == null) {
            // BUG-128：原实现 return 0，被 controller 映射成 500「删除失败」，误导为系统故障
            throw new RuntimeException("订单不存在或已被删除：" + id);
        }
        int itemCount = purchaseOrderMapper.countItemsByOrderNo(order.getOrderNo());
        if (itemCount > 0) {
            throw new RuntimeException("该订单有【" + itemCount + "】条采购明细，无法删除（请先删除明细）");
        }
        return purchaseOrderMapper.deleteById(id);
    }
}