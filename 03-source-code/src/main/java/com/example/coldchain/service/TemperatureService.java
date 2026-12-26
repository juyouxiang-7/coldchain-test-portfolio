package com.example.coldchain.service;

import com.example.coldchain.pojo.Temperature;
import java.time.LocalDateTime;
import java.util.List;

public interface TemperatureService {
    List<Temperature> listAll();
    Temperature getById(Long id);
    int add(Temperature temperature);
    int update(Temperature temperature);
    int delete(Long id);

    List<Temperature> searchByTaskId(String taskId);
    List<Temperature> searchByStatus(Integer status);
    List<Temperature> searchByVehiclePlate(String vehiclePlate);

    /** RQ-02：组合过滤 AND 语义（taskId/status/vehiclePlate 可任意组合，null 忽略） */
    List<Temperature> searchByConditions(String taskId, Integer status, String vehiclePlate);

    /** G6：任务最近一条温控记录时间（taskNo），无记录返回 null */
    LocalDateTime getLatestRecordTime(String taskNo);
}