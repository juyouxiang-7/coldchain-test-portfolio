package com.example.coldchain.mapper;

import com.example.coldchain.pojo.Vehicle;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface VehicleMapper {
    List<Vehicle> listAll();
    Vehicle getById(Long id);
    /** BUG-117：FOR UPDATE 行锁——并发绑车时串行化「校验+绑定」，防止后写覆盖前写造成双向撕裂 */
    Vehicle selectByPlateNoForUpdate(@Param("plateNo") String plateNo);

    Vehicle getByPlateNo(String plateNo);
    int insert(Vehicle vehicle);
    int update(Vehicle vehicle);
    int deleteById(Long id);
    long count();

    // BUG-53/57：动态 update 的 <if test="driverId!=null"> 会吞掉置空操作，
    // 解绑必须走专用 SQL 才能把 driver_id 真正写为 NULL
    int clearDriverByPlateNo(@Param("plateNo") String plateNo);
    int clearDriverByDriverId(@Param("driverId") Long driverId);
}
