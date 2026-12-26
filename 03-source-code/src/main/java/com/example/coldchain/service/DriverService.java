package com.example.coldchain.service;

import com.example.coldchain.pojo.Driver;
import java.util.List;
import java.util.Map;

public interface DriverService {
    List<Driver> listAll();

    Driver getById(Long id);

    Driver getByUsername(String username);

    int add(Driver driver);

    int update(Driver driver);

    int delete(Long id);

    long count();

    Map<String, Object> listByPage(String keyword, String status, String licenseType,
                                   int pageNum, int pageSize);

    boolean checkLicenseNoExists(String licenseNo, Long excludeId);
}