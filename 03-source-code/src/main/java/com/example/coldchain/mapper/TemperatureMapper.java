package com.example.coldchain.mapper;

import com.example.coldchain.pojo.Temperature;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.time.LocalDateTime;
import java.util.List;

@Mapper
public interface TemperatureMapper {
    List<Temperature> listAll();
    Temperature getById(Long id);
    int insert(Temperature temperature);
    int update(Temperature temperature);
    int delete(Long id);

    /** G6：任务最近一条温控记录时间（task_id 存 taskNo），无记录返回 null */
    LocalDateTime getLatestRecordTime(@Param("taskId") String taskId);

    List<Temperature> searchByTaskId(String taskId);
    List<Temperature> searchByStatus(Integer status);
    List<Temperature> searchByVehiclePlate(String vehiclePlate);

    /** RQ-02：组合过滤 AND 语义（taskId/status/vehiclePlate 可任意组合，null 忽略） */
    List<Temperature> searchByConditions(@Param("taskId") String taskId,
                                         @Param("status") Integer status,
                                         @Param("vehiclePlate") String vehiclePlate);
}