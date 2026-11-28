package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class PurchaseOrder {
    private Long id;
    private String orderNo;
    private Long supplierId;
    private Long warehouseId;
    private BigDecimal totalAmount;
    private String currency;             // 新增：币种 CNY/USD/THB/VND
    private Integer orderStatus;
    private LocalDateTime orderTime;
    private String remark;
    private java.time.LocalDateTime supplierConfirmTime;
    private String supplierConfirmBy;
    private Long customerId;            // C 端客户ID；B 端创建的订单为 null
    private Integer paymentStatus;      // 结算状态：0-未支付，1-已支付，2-已退款
    private LocalDateTime payTime;      // 支付时间
    private LocalDateTime createTime;
    private LocalDateTime updateTime;

    // 以下为联表展示字段
    private String supplierName;
    private String warehouseName;
    private LocalDateTime expectedDeliveryTime;

    public void setExpectedDeliveryTime(LocalDateTime expectedDeliveryTime) {
        this.expectedDeliveryTime = expectedDeliveryTime;
    }

    public LocalDateTime getExpectedDeliveryTime() {
        return expectedDeliveryTime;
    }
}