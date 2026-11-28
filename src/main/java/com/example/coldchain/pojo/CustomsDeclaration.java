package com.example.coldchain.pojo;

import java.math.BigDecimal;
import java.time.LocalDateTime;

public class CustomsDeclaration {
    private Long id;
    private String orderNo;
    private String declarationNo;
    private String cargoName;
    private String origin;
    private BigDecimal weight;
    private BigDecimal value;
    private String port;
    private Integer customsStatus;
    private LocalDateTime declareTime;
    private String remark;
    private String rejectReason;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;

    public CustomsDeclaration() {}

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }

    public String getOrderNo() { return orderNo; }
    public void setOrderNo(String orderNo) { this.orderNo = orderNo; }

    public String getDeclarationNo() { return declarationNo; }
    public void setDeclarationNo(String declarationNo) { this.declarationNo = declarationNo; }

    public String getCargoName() { return cargoName; }
    public void setCargoName(String cargoName) { this.cargoName = cargoName; }

    public String getOrigin() { return origin; }
    public void setOrigin(String origin) { this.origin = origin; }

    public BigDecimal getWeight() { return weight; }
    public void setWeight(BigDecimal weight) { this.weight = weight; }

    public BigDecimal getValue() { return value; }
    public void setValue(BigDecimal value) { this.value = value; }

    public String getPort() { return port; }
    public void setPort(String port) { this.port = port; }

    public Integer getCustomsStatus() { return customsStatus; }
    public void setCustomsStatus(Integer customsStatus) { this.customsStatus = customsStatus; }

    public LocalDateTime getDeclareTime() { return declareTime; }
    public void setDeclareTime(LocalDateTime declareTime) { this.declareTime = declareTime; }

    public String getRemark() { return remark; }
    public void setRemark(String remark) { this.remark = remark; }

    public String getRejectReason() { return rejectReason; }
    public void setRejectReason(String rejectReason) { this.rejectReason = rejectReason; }

    public LocalDateTime getCreateTime() { return createTime; }
    public void setCreateTime(LocalDateTime createTime) { this.createTime = createTime; }

    public LocalDateTime getUpdateTime() { return updateTime; }
    public void setUpdateTime(LocalDateTime updateTime) { this.updateTime = updateTime; }
}