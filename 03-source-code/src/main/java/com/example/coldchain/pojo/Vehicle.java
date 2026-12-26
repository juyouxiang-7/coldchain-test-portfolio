package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class Vehicle {
    private Long id;
    private String plateNo;
    private String vehicleType;
    private BigDecimal maxLoad;
    private BigDecimal tempMin;
    private BigDecimal tempMax;
    private Long driverId;
    private Integer vehicleStatus;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}