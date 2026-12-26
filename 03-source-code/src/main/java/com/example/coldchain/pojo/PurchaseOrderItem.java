package com.example.coldchain.pojo;

import lombok.Data;
import java.math.BigDecimal;

@Data
public class PurchaseOrderItem {
    private Long id;
    private String orderNo;
    private Long goodsId;
    private BigDecimal goodsNum;
    private BigDecimal unitPrice;
    private BigDecimal subtotal;
}