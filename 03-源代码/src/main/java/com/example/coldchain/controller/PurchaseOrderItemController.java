package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.PurchaseOrderItem;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.OrderAmountService;
import com.example.coldchain.service.PurchaseOrderItemService;
import com.example.coldchain.service.PurchaseOrderService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;

@RestController
@RequestMapping("/item")
public class PurchaseOrderItemController {
    @Autowired
    private PurchaseOrderItemService itemService;

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private OrderAmountService orderAmountService;

    @Autowired
    private GoodsService goodsService;

    @GetMapping("/list")
    public Result<List<PurchaseOrderItem>> list(){
        return Result.ok(itemService.listAll());
    }

    @GetMapping("/order/{orderNo}")
    public Result<List<PurchaseOrderItem>> listByOrder(@PathVariable String orderNo){
        return Result.ok(itemService.listByOrderNo(orderNo));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody PurchaseOrderItem item){
        // BUG-44：明细数量/单价校验，防 0/负值脏数据入库
        if (item.getGoodsNum() == null || item.getGoodsNum().signum() <= 0) {
            return Result.fail(400, "商品数量（goodsNum）必须大于 0");
        }
        if (item.getUnitPrice() == null || item.getUnitPrice().signum() < 0) {
            return Result.fail(400, "单价（unitPrice）不能为空或负数");
        }
        if (item.getOrderNo() == null || item.getOrderNo().trim().isEmpty()) {
            return Result.fail(400, "订单编号（orderNo）不能为空");
        }
        PurchaseOrder order = purchaseOrderService.getByOrderNo(item.getOrderNo());
        if (order == null) {
            return Result.fail(400, "订单不存在：" + item.getOrderNo());
        }
        // BUG-91：商品引用校验。原实现只校验数量/单价/订单号，goodsId 不存在时插入撞外键 → 500
        if (item.getGoodsId() != null && goodsService.getById(item.getGoodsId()) == null) {
            return Result.fail(400, "商品不存在：" + item.getGoodsId());
        }
        // RQ-01：小计由服务端计算（单价 × 数量），不收前端传值，保证与总额同源
        item.setSubtotal(item.getUnitPrice().multiply(item.getGoodsNum()).setScale(2, RoundingMode.HALF_UP));
        if (itemService.add(item) <= 0) {
            return Result.fail(500, "添加失败");
        }
        // RQ-01：明细落库后立即按明细重算订单总额，杜绝「明细变了金额没变」
        orderAmountService.recalcTotal(item.getOrderNo());
        return Result.ok("添加成功", null);
    }

    /**
     * RQ-01 决策：禁止直接删除订单明细。
     * 删除明细会让「总额=Σ明细」不变量失效（历史实现直接删行、不回算金额，留下空明细订单仍可支付）。
     * 明细维护统一走 POST /c/order/{id}/modify（该路径会重算金额并校验库存）。
     */
    @RequirePermission("biz:write")

    @DeleteMapping("/order/{orderNo}")
    public Result<Void> delByOrder(@PathVariable String orderNo){
        return Result.fail(400,
                "禁止直接删除订单明细（" + orderNo + "），明细维护请走「修改订单」入口 /c/order/{id}/modify");
    }
}
