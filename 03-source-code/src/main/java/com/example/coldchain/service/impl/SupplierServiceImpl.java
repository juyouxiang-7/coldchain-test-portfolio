package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.SupplierMapper;
import com.example.coldchain.pojo.Supplier;
import com.example.coldchain.service.SupplierService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class SupplierServiceImpl implements SupplierService {

    @Autowired
    private SupplierMapper supplierMapper;

    @Override
    public List<Supplier> listAll() {
        return supplierMapper.listAll();
    }

    @Override
    public int update(Supplier supplier) {
        return supplierMapper.update(supplier);
    }

    @Override
    public int delete(Long id) {
        // BUG-128：先判存在，避免"不存在"被报成 500「删除失败」
        if (supplierMapper.getById(id) == null) {
            throw new RuntimeException("供应商不存在或已被删除：" + id);
        }
        // BUG-115：软删除不触发外键约束，被采购单引用的供应商照样被删 →
        // 该供应商名下商品全部无法建货/下单（R7 实测 goods/add 报「供应商不存在」）。
        int refOrders = supplierMapper.countPurchaseOrders(id);
        if (refOrders > 0) {
            throw new RuntimeException("该供应商被【" + refOrders + "】张采购订单引用，无法删除");
        }
        return supplierMapper.deleteById(id);
    }

    @Override
    public List<Supplier> searchByKeyword(String keyword) {
        return supplierMapper.searchByKeyword(keyword);
    }

    @Override
    public List<Supplier> searchByStatus(Integer status) {
        return supplierMapper.searchByStatus(status);
    }

    @Override
    public Supplier getById(Long id) {
        return supplierMapper.getById(id);
    }

    @Override
    public Supplier getByUsername(String username) {
        return supplierMapper.getByUsername(username);
    }

    @Override
    public int openAccount(Long id, String username, String password) {
        return supplierMapper.openAccount(id, username, password);
    }

    @Override
    public Supplier getByName(String supplierName) {
        return supplierMapper.getByName(supplierName);
    }

    @Override
    public int add(Supplier supplier) {
        // BUG-129：NOT NULL 只拦 null，空串/纯空格能入库；前端 `!form.supplierName` 也拦不住 "   "
        String name = requireName(supplier.getSupplierName());
        supplier.setSupplierName(name);
        // BUG-41：供应商名称唯一性校验（与货物 goodsNo 对齐）
        if (getByName(name) != null) {
            throw new RuntimeException("供应商名称【" + name + "】已存在");
        }
        return supplierMapper.insert(supplier);
    }

    private String requireName(String name) {
        if (name == null || name.trim().isEmpty()) {
            throw new RuntimeException("供应商名称不能为空");
        }
        return name.trim();
    }

}