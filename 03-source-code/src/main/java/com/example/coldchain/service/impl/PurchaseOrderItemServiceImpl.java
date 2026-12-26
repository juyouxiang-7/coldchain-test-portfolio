package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.PurchaseOrderItemMapper;
import com.example.coldchain.pojo.PurchaseOrderItem;
import com.example.coldchain.service.PurchaseOrderItemService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class PurchaseOrderItemServiceImpl implements PurchaseOrderItemService {

    @Autowired
    private PurchaseOrderItemMapper purchaseOrderItemMapper;

    @Override
    public List<PurchaseOrderItem> listAll() {
        return purchaseOrderItemMapper.listAll();
    }

    @Override
    public List<PurchaseOrderItem> listByOrderNo(String orderNo) {
        return purchaseOrderItemMapper.listByOrderNo(orderNo);
    }

    @Override
    public int add(PurchaseOrderItem item) {
        return purchaseOrderItemMapper.insert(item);
    }

    @Override
    public int deleteByOrderNo(String orderNo) {
        return purchaseOrderItemMapper.deleteByOrderNo(orderNo);
    }

    @Override
    public int update(PurchaseOrderItem item) {
        return purchaseOrderItemMapper.update(item);
    }
}