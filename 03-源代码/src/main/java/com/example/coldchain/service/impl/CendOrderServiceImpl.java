package com.example.coldchain.service.impl;

import com.example.coldchain.pojo.Goods;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.PurchaseOrderItem;
import com.example.coldchain.pojo.Warehouse;
import com.example.coldchain.service.CendOrderService;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.OrderAmountService;
import com.example.coldchain.service.PurchaseOrderItemService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.service.WarehouseService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.concurrent.ThreadLocalRandom;

@Service
public class CendOrderServiceImpl implements CendOrderService {

    private static final DateTimeFormatter ORDER_NO_FMT = DateTimeFormatter.ofPattern("yyyyMMddHHmmss");

    @Autowired
    private GoodsService goodsService;

    @Autowired
    private WarehouseService warehouseService;

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private PurchaseOrderItemService purchaseOrderItemService;

    @Autowired
    private OrderAmountService orderAmountService;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public PurchaseOrder createCustomerOrder(Long customerId, Long goodsId, Long warehouseId, Double quantity) {
        Goods goods = goodsService.getById(goodsId);
        if (goods == null || goods.getStatus() == null || goods.getStatus() != 1) {
            throw new IllegalArgumentException("商品不存在或已下架");
        }
        Warehouse warehouse = warehouseService.getById(warehouseId);
        if (warehouse == null) {
            throw new IllegalArgumentException("仓库不存在");
        }
        if (quantity == null || quantity <= 0) {
            throw new IllegalArgumentException("购买数量必须大于0");
        }
        // G3：库存按件管理，数量必须为正整数
        if (quantity != Math.floor(quantity)) {
            throw new IllegalArgumentException("购买数量必须为整数件数");
        }
        int qtyInt = quantity.intValue();

        // G3：先原子扣减库存（where stock >= qty，并发安全；事务内失败自动回滚扣减）
        if (goodsService.deductStock(goodsId, qtyInt) <= 0) {
            throw new IllegalArgumentException("库存不足，剩余库存 " + (goods.getStock() != null ? goods.getStock() : 0) + " 件");
        }
        // G3：扣后库存归零自动下架，C 端不可见
        goodsService.offlineIfSoldOut(goodsId);

        BigDecimal qty = BigDecimal.valueOf(quantity).setScale(2, RoundingMode.HALF_UP);
        BigDecimal price = goods.getPrice() != null ? goods.getPrice() : BigDecimal.ZERO;
        BigDecimal subtotal = price.multiply(qty).setScale(2, RoundingMode.HALF_UP);

        // 自动生成 C 端订单号：C + 时间戳 + 3 位随机数
        String orderNo = "C" + LocalDateTime.now().format(ORDER_NO_FMT)
                + String.format("%03d", ThreadLocalRandom.current().nextInt(1000));

        PurchaseOrder order = new PurchaseOrder();
        order.setOrderNo(orderNo);
        order.setSupplierId(goods.getSupplierId());      // 供应商取商品所属
        order.setWarehouseId(warehouseId);
        order.setTotalAmount(subtotal);
        order.setCurrency("CNY");
        order.setOrderStatus(0);                          // 待确认，等 B 端处理
        order.setOrderTime(LocalDateTime.now());
        order.setCustomerId(customerId);
        order.setRemark("C端客户下单");
        if (purchaseOrderService.add(order) <= 0) {
            throw new RuntimeException("下单失败：订单写入异常");
        }

        PurchaseOrderItem item = new PurchaseOrderItem();
        item.setOrderNo(orderNo);
        item.setGoodsId(goodsId);
        item.setGoodsNum(qty);
        item.setUnitPrice(price);
        item.setSubtotal(subtotal);
        if (purchaseOrderItemService.add(item) <= 0) {
            throw new RuntimeException("下单失败：明细写入异常");
        }

        // RQ-01：以下单明细为唯一来源回写总额，保证「订单总额 = Σ明细小计」不变量恒成立
        orderAmountService.recalcTotal(orderNo);

        return order;
    }
}
