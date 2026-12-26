package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class Warehouse {
    private Long id;
    private String warehouseName;
    private String warehouseType;
    private String address;
    private String managerName;
    private String managerPhone;
    private BigDecimal minTemp;
    private BigDecimal maxTemp;
    private Integer status;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}