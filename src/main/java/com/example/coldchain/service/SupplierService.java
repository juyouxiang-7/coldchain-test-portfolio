package com.example.coldchain.service;

import com.example.coldchain.pojo.Supplier;
import java.util.List;

public interface SupplierService {
    List<Supplier> listAll();
    Supplier getById(Long id);

    Supplier getByUsername(String username);

    int openAccount(Long id, String username, String password);
    Supplier getByName(String supplierName);
    int add(Supplier supplier);
    int update(Supplier supplier);
    int delete(Long id);

    List<Supplier> searchByKeyword(String keyword);

    List<Supplier> searchByStatus(Integer status);
}
