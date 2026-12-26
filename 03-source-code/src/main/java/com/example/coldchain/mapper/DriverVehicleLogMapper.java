package com.example.coldchain.mapper;

import com.example.coldchain.pojo.DriverVehicleLog;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.List;

@Mapper
public interface DriverVehicleLogMapper {
    int insert(DriverVehicleLog log);

    /** 按 driverId / 车牌任意组合检索（AND 语义，null 忽略），按时间倒序 */
    List<DriverVehicleLog> searchByConditions(@Param("driverId") Long driverId,
                                              @Param("vehiclePlate") String vehiclePlate);
}
