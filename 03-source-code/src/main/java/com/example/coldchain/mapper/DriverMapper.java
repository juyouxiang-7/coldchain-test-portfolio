package com.example.coldchain.mapper;

import com.example.coldchain.pojo.Driver;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface DriverMapper {
    List<Driver> listAll();

    Driver getById(Long id);

    Driver getByLicenseNo(@Param("licenseNo") String licenseNo);

    Driver getByUsername(@Param("username") String username);

    int insert(Driver driver);

    int update(Driver driver);

    int deleteById(Long id);

    long count();

    // 在 DriverMapper.java 中添加

    /**
     * 根据车牌号查询绑定的司机
     * @param vehiclePlate 车牌号
     * @return 司机信息
     */
    Driver getByVehiclePlate(@Param("vehiclePlate") String vehiclePlate);

    List<Driver> listByPage(@Param("keyword") String keyword,
                            @Param("status") String status,
                            @Param("licenseType") String licenseType,
                            @Param("offset") int offset,
                            @Param("pageSize") int pageSize);

    long countByCondition(@Param("keyword") String keyword,
                          @Param("status") String status,
                          @Param("licenseType") String licenseType);

    // BUG-53/57：同上，解绑（置空 vehicle_plate）走专用 SQL
    int clearVehiclePlateById(@Param("id") Long id);
}
