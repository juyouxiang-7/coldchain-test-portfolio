package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.Goods;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.PurchaseOrderItem;
import com.example.coldchain.pojo.Supplier;
import com.example.coldchain.service.AutoDispatchService;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.OrderCompensationService;
import com.example.coldchain.service.PurchaseOrderItemService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.service.SupplierService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 供应商端 H5 接口（/m/supplier/**，RoleInterceptor 校验 loginSupplier）
 * 核心安全边界：供应商只能看/操作 supplierId 等于自己的商品与订单
 */
@RestController
@RequestMapping("/m/supplier")
public class SupplierApiController {

    private static final Logger log = LoggerFactory.getLogger(SupplierApiController.class);

    @Autowired
    private GoodsService goodsService;

    @Autowired
    private AutoDispatchService autoDispatchService;

    @Autowired
    private SupplierService supplierService;

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private PurchaseOrderItemService purchaseOrderItemService;

    /** BUG-75/76：拒单原子编排（级联顺序 + 事务 + 不吞异常） */
    @Autowired
    private OrderCompensationService orderCompensationService;

    /** 我的商品（仅归属自己的）F3：SQL 按归属供应商查询 */
    @GetMapping("/goods")
    public Result<List<Map<String, Object>>> myGoods(@RequestParam(required = false) String keyword,
                                                     HttpServletRequest request) {
        Long supplierId = currentSupplierId(request);
        List<Goods> all = goodsService.listBySupplierId(supplierId, keyword != null ? keyword.trim() : null);
        List<Map<String, Object>> data = new ArrayList<>();
        for (Goods g : all) {
            Map<String, Object> item = new HashMap<>();
            item.put("id", g.getId());
            item.put("goodsNo", g.getGoodsNo());
            item.put("goodsName", g.getGoodsName());
            item.put("goodsCategory", g.getGoodsCategory());
            item.put("price", g.getPrice());
            item.put("unit", g.getUnit());
            item.put("standardTemp", g.getStandardTemp());
            item.put("stock", g.getStock()); // G3
            item.put("status", g.getStatus());
            data.add(item);
        }
        return Result.ok(data);
    }

    /** 商品上架/下架（归属校验；status 仅允许 0 下架 / 1 上架） */
    @PostMapping("/goods/{id}/status")
    public Result<Void> changeGoodsStatus(@PathVariable Long id,
                                          @RequestBody Map<String, Object> body,
                                          HttpServletRequest request) {
        Long supplierId = currentSupplierId(request);
        Integer status = toInt(body.get("status"));
        if (status == null || (status != 0 && status != 1)) {
            return Result.fail(400, "status 仅允许 0（下架）/ 1（上架）");
        }
        Goods goods = goodsService.getById(id);
        if (goods == null) {
            return Result.fail(404, "商品不存在");
        }
        if (!supplierId.equals(goods.getSupplierId())) {
            return Result.fail(403, "无权操作他人商品");
        }
        if (goods.getStatus() != null && goods.getStatus().equals(status)) {
            return Result.fail(400, status == 1 ? "商品已是上架状态" : "商品已是下架状态");
        }
        Goods upd = new Goods();
        upd.setId(id);
        upd.setStatus(status);
        return goodsService.update(upd) > 0 ? Result.ok(status == 1 ? "已上架" : "已下架，C端不再展示", null)
                : Result.fail(500, "操作失败");
    }

    /**
     * G3：商品编辑（改价格/库存），仅归属本人（他人 403）
     * 改价不影响历史订单金额——订单明细存的是下单时价格快照
     */
    @PostMapping("/goods/{id}/update")
    public Result<Void> updateGoods(@PathVariable Long id,
                                    @RequestBody Map<String, Object> body,
                                    HttpServletRequest request) {
        Long supplierId = currentSupplierId(request);
        Goods goods = goodsService.getById(id);
        if (goods == null) {
            return Result.fail(404, "商品不存在");
        }
        if (!supplierId.equals(goods.getSupplierId())) {
            return Result.fail(403, "无权操作他人商品");
        }

        Goods upd = new Goods();
        upd.setId(id);
        Object priceObj = body.get("price");
        if (priceObj != null) {
            BigDecimal price;
            try {
                price = new BigDecimal(priceObj.toString().trim());
            } catch (NumberFormatException e) {
                return Result.fail(400, "价格格式非法");
            }
            if (price.compareTo(BigDecimal.ZERO) < 0) {
                return Result.fail(400, "价格不能为负数");
            }
            upd.setPrice(price);
        }
        Integer stock = toInt(body.get("stock"));
        if (stock != null) {
            if (stock < 0) {
                return Result.fail(400, "库存不能为负数");
            }
            upd.setStock(stock);
        }
        if (upd.getPrice() == null && upd.getStock() == null) {
            return Result.fail(400, "无需要修改的字段");
        }
        return goodsService.update(upd) > 0 ? Result.ok("商品已更新", null) : Result.fail(500, "更新失败");
    }

    /** 收到的订单（按 supplier_id 过滤，倒序）F3：SQL 按归属供应商查询 */
    @GetMapping("/orders")
    public Result<List<Map<String, Object>>> myOrders(@RequestParam(required = false) Integer orderStatus,
                                                      HttpServletRequest request) {
        Long supplierId = currentSupplierId(request);
        List<PurchaseOrder> all = purchaseOrderService.listBySupplierId(supplierId, orderStatus);
        List<Map<String, Object>> data = new ArrayList<>();
        for (PurchaseOrder o : all) {
            data.add(orderView(o));
        }
        return Result.ok(data);
    }

    /** 订单详情（含商品明细） */
    @GetMapping("/order/{id}")
    public Result<Map<String, Object>> orderDetail(@PathVariable Long id, HttpServletRequest request) {
        Long supplierId = currentSupplierId(request);
        PurchaseOrder order = purchaseOrderService.getById(id);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        if (!supplierId.equals(order.getSupplierId())) {
            return Result.fail(403, "无权查看他人订单");
        }
        List<PurchaseOrderItem> items = purchaseOrderItemService.listByOrderNo(order.getOrderNo());
        Map<String, Object> data = new HashMap<>();
        data.put("order", orderView(order));
        data.put("items", items);
        return Result.ok(data);
    }

    /** 结算汇总：按支付状态聚合自己的订单 F3：SQL 按归属供应商查询 */
    @GetMapping("/summary")
    public Result<Map<String, Object>> summary(HttpServletRequest request) {
        Long supplierId = currentSupplierId(request);
        List<PurchaseOrder> all = purchaseOrderService.listBySupplierId(supplierId, null);
        BigDecimal paid = BigDecimal.ZERO, unpaid = BigDecimal.ZERO, refunded = BigDecimal.ZERO;
        int paidCount = 0, unpaidCount = 0, refundedCount = 0;
        for (PurchaseOrder o : all) {
            BigDecimal amt = o.getTotalAmount() != null ? o.getTotalAmount() : BigDecimal.ZERO;
            Integer ps = o.getPaymentStatus();
            if (ps != null && ps == 1) {
                paid = paid.add(amt); paidCount++;
            } else if (ps != null && ps == 2) {
                refunded = refunded.add(amt); refundedCount++;
            } else {
                unpaid = unpaid.add(amt); unpaidCount++;
            }
        }
        Map<String, Object> data = new HashMap<>();
        data.put("paidAmount", paid); data.put("paidCount", paidCount);
        data.put("unpaidAmount", unpaid); data.put("unpaidCount", unpaidCount);
        data.put("refundedAmount", refunded); data.put("refundedCount", refundedCount);
        return Result.ok(data);
    }

    /**
     * G8：供应商确认接单（仅已确认订单）
     * 记录确认时间与操作人（supplier_confirm_time/by）
     */
    @PostMapping("/order/{id}/accept")
    public Result<Void> acceptOrder(@PathVariable Long id, HttpServletRequest request) {
        Long supplierId = currentSupplierId(request);
        PurchaseOrder order = purchaseOrderService.getById(id);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        if (!supplierId.equals(order.getSupplierId())) {
            return Result.fail(403, "无权操作他人订单");
        }
        if (order.getOrderStatus() == null || order.getOrderStatus() != 1) {
            return Result.fail(400, "仅「已确认」订单可执行接单确认");
        }
        if (order.getSupplierConfirmTime() != null) {
            return Result.fail(400, "该订单已确认接单，请勿重复操作");
        }
        PurchaseOrder upd = new PurchaseOrder();
        upd.setId(id);
        upd.setSupplierConfirmTime(java.time.LocalDateTime.now());
        upd.setSupplierConfirmBy("supplier#" + supplierId);
        return purchaseOrderService.update(upd) > 0 ? Result.ok("已确认接单，供货责任生效", null)
                : Result.fail(500, "操作失败");
    }

    /**
     * G8：供应商拒单（必填原因）→ 订单取消 + 已付自动退款 + 级联作废任务 + 回滚库存
     */
    @PostMapping("/order/{id}/reject")
    public Result<Void> rejectOrder(@PathVariable Long id,
                                    @RequestBody Map<String, Object> body,
                                    HttpServletRequest request) {
        Long supplierId = currentSupplierId(request);
        String reason = body.get("reason") instanceof String ? ((String) body.get("reason")).trim() : null;
        if (reason == null || reason.isEmpty()) {
            return Result.fail(400, "拒单必须填写原因");
        }
        PurchaseOrder order = purchaseOrderService.getById(id);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        if (!supplierId.equals(order.getSupplierId())) {
            return Result.fail(403, "无权操作他人订单");
        }
        if (order.getOrderStatus() == null || order.getOrderStatus() != 1) {
            return Result.fail(400, "仅「已确认」订单可拒单");
        }

        // BUG-75/76：先作废任务再改订单状态，四步原子化；异常不吞，整体回滚
        boolean paid = order.getPaymentStatus() != null && order.getPaymentStatus() == 1;
        int cancelledTasks;
        try {
            cancelledTasks = orderCompensationService.rejectOrderWithCascade(id, paid, reason);
        } catch (IllegalStateException e) {
            return Result.fail(400, e.getMessage());
        } catch (Exception e) {
            log.error("[拒单] 订单 {} 拒单失败，已整体回滚", id, e);
            return Result.fail(500, "拒单失败，请稍后重试");
        }

        return Result.ok("已拒单" + (paid ? "，已自动退款" : "")
                + (cancelledTasks > 0 ? "，" + cancelledTasks + " 个关联任务已作废" : ""), null);
    }

    private Map<String, Object> orderView(PurchaseOrder o) {
        Map<String, Object> item = new HashMap<>();
        item.put("id", o.getId());
        item.put("orderNo", o.getOrderNo());
        item.put("totalAmount", o.getTotalAmount());
        item.put("currency", o.getCurrency());
        item.put("orderStatus", o.getOrderStatus());
        item.put("orderTime", o.getOrderTime());
        item.put("paymentStatus", o.getPaymentStatus());
        item.put("payTime", o.getPayTime());
        item.put("supplierConfirmTime", o.getSupplierConfirmTime()); // G8
        item.put("supplierConfirmBy", o.getSupplierConfirmBy());     // G8
        item.put("remark", o.getRemark());
        return item;
    }

    private Long currentSupplierId(HttpServletRequest request) {
        HttpSession session = request.getSession();
        Object v = session.getAttribute("loginSupplier");
        return v instanceof Long ? (Long) v : null;
    }

    private Integer toInt(Object v) {
        if (v == null) return null;
        if (v instanceof Number) return ((Number) v).intValue();
        try {
            return Integer.parseInt(v.toString().trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
