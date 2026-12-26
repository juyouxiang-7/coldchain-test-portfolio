package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class TransportTask {
    private Long id;
    private Integer deleted; // F-08 软删除标志：0-在用 1-已删除
    private String taskNo;
    private Long routeId;
    private Long vehicleId;
    private Long driverId;
    private Long customsDriverId;
    private Long customsVehicleId;
    private String orderNo;
    private String cargoType;
    private BigDecimal requireTemp;
    private LocalDateTime planStartTime;
    private LocalDateTime planEndTime;
    private LocalDateTime actualStartTime;
    private LocalDateTime actualEndTime;
    private Integer taskStatus;
    private String remark;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;

    private String driverName;
    private String customsDriverName;
    private String vehiclePlateNo;
    private String customsVehiclePlateNo;
    private String routeName;
    private String startPoint;
    private String endPoint;
}