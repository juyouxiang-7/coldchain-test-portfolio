package com.example.coldchain.mapper;

import com.example.coldchain.pojo.Warehouse;
import org.apache.ibatis.annotations.Mapper;
import java.util.List;

@Mapper
public interface WarehouseMapper {
    List<Warehouse> listAll();
    Warehouse getById(Long id);
    Warehouse getByName(String warehouseName);
    int insert(Warehouse warehouse);
    int update(Warehouse warehouse);
    int deleteById(Long id);

    /** BUG-132 批次·R4 文案对齐：引用计数 */
    int countPurchaseOrders(Long warehouseId);
    int countRoutes(Long warehouseId);
    long count();
}
