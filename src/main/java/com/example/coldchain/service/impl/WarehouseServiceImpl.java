package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.WarehouseMapper;
import com.example.coldchain.pojo.Warehouse;
import com.example.coldchain.service.WarehouseService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class WarehouseServiceImpl implements WarehouseService {

    @Autowired
    private WarehouseMapper warehouseMapper;

    @Override
    public List<Warehouse> listAll() {
        return warehouseMapper.listAll();
    }

    @Override
    public Warehouse getById(Long id) {
        return warehouseMapper.getById(id);
    }

    @Override
    public Warehouse getByName(String warehouseName) {
        return warehouseMapper.getByName(warehouseName);
    }

    @Override
    public int add(Warehouse warehouse) {
        // BUG-129：NOT NULL 只拦 null，空串/纯空格能入库；前端 `!form.x` 也拦不住 "   "
        String name = requireName(warehouse.getWarehouseName());
        warehouse.setWarehouseName(name);
        // BUG-127：与供应商 BUG-41 同口径，同类主数据必须查重（原 getByName 定义了却从未调用）
        checkNameUnique(name, null);
        return warehouseMapper.insert(warehouse);
    }

    @Override
    public int update(Warehouse warehouse) {
        // 部分更新场景（字段为 null 表示不改该列）不校验，避免误伤内部只改状态的调用
        if (warehouse.getWarehouseName() != null) {
            String name = requireName(warehouse.getWarehouseName());
            warehouse.setWarehouseName(name);
            checkNameUnique(name, warehouse.getId());
        }
        return warehouseMapper.update(warehouse);
    }

    @Override
    public int delete(Long id) {
        // BUG-128：影响行数为 0 既可能是"不存在"也可能是"已删"，原实现被无差别报成 500「删除失败」，
        // 把"数据本来就不在"说成系统故障。改为先判存在，给出可读文案。
        if (warehouseMapper.getById(id) == null) {
            throw new RuntimeException("仓库不存在或已被删除：" + id);
        }
        // R4 文案对齐（BUG-132 批次）：引用计数前置于删除，拦截时说清被谁引用、多少条，
        // 不再依赖 DB 外键兜底给 409 通用文案（与 supplier/goods 口径一致）
        int refOrders = warehouseMapper.countPurchaseOrders(id);
        int refRoutes = warehouseMapper.countRoutes(id);
        if (refOrders + refRoutes > 0) {
            StringBuilder msg = new StringBuilder("该仓库被");
            if (refOrders > 0) msg.append("【").append(refOrders).append("】张采购订单");
            if (refOrders > 0 && refRoutes > 0) msg.append("、");
            if (refRoutes > 0) msg.append("【").append(refRoutes).append("】条运输路线");
            msg.append("引用，无法删除");
            throw new RuntimeException(msg.toString());
        }
        return warehouseMapper.deleteById(id);
    }

    @Override
    public long count() {
        return warehouseMapper.count();
    }

    /** trim 后非空，返回归一化名称 */
    private String requireName(String name) {
        if (name == null || name.trim().isEmpty()) {
            throw new RuntimeException("仓库名称不能为空");
        }
        return name.trim();
    }

    /** 同名校验；selfId 非空时排除自身（update 场景） */
    private void checkNameUnique(String name, Long selfId) {
        Warehouse exist = warehouseMapper.getByName(name);
        if (exist != null && (selfId == null || !exist.getId().equals(selfId))) {
            throw new RuntimeException("仓库名称【" + name + "】已存在");
        }
    }
}
