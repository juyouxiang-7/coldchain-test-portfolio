package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class TransportMonitor {
    private Long id;
    private Long taskId;
    private Long vehicleId;
    private LocalDateTime recordTime;
    private BigDecimal currentTemp;
    private Integer currentHumidity;
    private String location;
    private BigDecimal speed;
    private Integer tempStatus;
    private String deviceNo;
    private LocalDateTime createTime;
}