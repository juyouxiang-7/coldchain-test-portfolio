package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class Temperature {
    private Long id;
    private String taskId;
    private String vehiclePlate;
    private BigDecimal currentTemp;
    private BigDecimal minTemp;
    private BigDecimal maxTemp;
    private Integer status;
    private LocalDateTime recordTime;
    private String location;
    private String remark;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
    private BigDecimal currentHumidity;// 湿度
}