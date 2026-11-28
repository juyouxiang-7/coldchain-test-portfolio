package com.example.coldchain.service;

import com.example.coldchain.pojo.Warehouse;
import java.util.List;

public interface WarehouseService {
    List<Warehouse> listAll();
    Warehouse getById(Long id);
    Warehouse getByName(String warehouseName);
    int add(Warehouse warehouse);
    int update(Warehouse warehouse);
    int delete(Long id);

    long count();
}
