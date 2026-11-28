package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class TransportRoute {
    private Long id;
    private String routeName;
    private Long startWarehouseId;
    private Long endWarehouseId;
    private String startPoint;
    private String endPoint;
    private String waypoints;
    private BigDecimal routeDistance;
    private Integer expectedDuration;
    private Integer routeStatus;
    private String remark;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}