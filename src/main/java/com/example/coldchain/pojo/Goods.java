package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class Goods {
    private Long id;
    private Integer deleted; // F-08 软删除标志：0-在用 1-已删除
    private String goodsNo;
    private String goodsName;
    private String goodsCategory;
    private Long supplierId;
    private BigDecimal standardTemp;
    private Integer standardHumidity;
    private Integer shelfLife;
    private String unit;
    private BigDecimal price;
    private Integer stock;
    private Integer status;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}