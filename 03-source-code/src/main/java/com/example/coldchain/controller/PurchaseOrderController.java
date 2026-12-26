package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.Supplier;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.pojo.Warehouse;
import com.example.coldchain.service.AutoDispatchService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.service.SupplierService;
import com.example.coldchain.service.TransportTaskService;
import com.example.coldchain.service.WarehouseService;
import com.example.coldchain.util.ConvertUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/purchase")

public class PurchaseOrderController {

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private SupplierService supplierService;

    @Autowired
    private WarehouseService warehouseService;

    @Autowired
    private AutoDispatchService autoDispatchService;

    @Autowired
    private TransportTaskService transportTaskService;

    @GetMapping("/list")
    public Result<List<PurchaseOrder>> list() {
        return Result.ok(purchaseOrderService.listAll());
    }

    /**
     * RQ-04 A：服务端分页（筛选 + 分页同一查询，"先筛后分页" 语义正确）。
     * 保留 /purchase/list 全量端点不动，存量调用方（报关页下拉、测试用例）零影响。
     */
    @GetMapping("/page")
    public Result<Map<String, Object>> page(@RequestParam(required = false) String keyword,
                                            @RequestParam(required = false) Integer status,
                                            @RequestParam(defaultValue = "1") int page,
                                            @RequestParam(defaultValue = "20") int size) {
        return Result.ok(purchaseOrderService.page(keyword, status, page, size));
    }

    @GetMapping("/{id}")
    public Result<PurchaseOrder> getById(@PathVariable Long id) {
        return Result.ok(purchaseOrderService.getById(id));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody Map<String, Object> requestData) {
        String orderNo = (String) requestData.get("orderNo");
        if (orderNo == null || orderNo.trim().isEmpty()) {
            return Result.fail(400, "订单编号不能为空");
        }

        Long supplierId = ConvertUtil.toLong(requestData.get("supplierId"));
        Long warehouseId = ConvertUtil.toLong(requestData.get("warehouseId"));

        if (supplierId == null) {
            return Result.fail(400, "缺少供应商ID");
        }
        if (warehouseId == null) {
            return Result.fail(400, "缺少仓库ID");
        }

        Supplier supplier = supplierService.getById(supplierId);
        if (supplier == null) {
            return Result.fail(400, "供应商不存在");
        }

        Warehouse warehouse = warehouseService.getById(warehouseId);
        if (warehouse == null) {
            return Result.fail(400, "仓库不存在");
        }

        PurchaseOrder purchaseOrder = new PurchaseOrder();
        purchaseOrder.setOrderNo(orderNo);
        purchaseOrder.setSupplierId(supplierId);
        purchaseOrder.setWarehouseId(warehouseId);
        // RQ-01：总额只由明细聚合。新建时明细尚未录入，初始 0；
        // 通过 /item/add 增加明细时会立即重算（不接受前端传入的 totalAmount）
        purchaseOrder.setTotalAmount(BigDecimal.ZERO);
        purchaseOrder.setOrderTime(ConvertUtil.toLocalDateTime(requestData.get("orderTime")));
        // BUG-43：orderTime 为 NOT NULL 列，未传时默认当前时间，防 DB 异常直出 500
        if (purchaseOrder.getOrderTime() == null) {
            purchaseOrder.setOrderTime(java.time.LocalDateTime.now());
        }
        purchaseOrder.setOrderStatus(ConvertUtil.toInt(requestData.get("orderStatus")));
        purchaseOrder.setRemark((String) requestData.get("remark"));
        purchaseOrder.setCurrency((String) requestData.get("currency"));

        return purchaseOrderService.add(purchaseOrder) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody Map<String, Object> requestData) {
        Long id = ConvertUtil.toLong(requestData.get("id"));
        if (id == null) {
            return Result.fail(400, "缺少订单ID");
        }

        PurchaseOrder existingOrder = purchaseOrderService.getById(id);
        if (existingOrder == null) {
            return Result.fail(404, "订单不存在");
        }

        // 「确认订单」专属路径：0-待确认 → 1-已确认 时自动排运输任务（同事务，资源不足整体失败）
        Integer incomingStatus = ConvertUtil.toInt(requestData.get("orderStatus"));
        boolean confirmTransition = incomingStatus != null && incomingStatus == 1
                && existingOrder.getOrderStatus() != null && existingOrder.getOrderStatus() == 0;
        if (confirmTransition) {
            try {
                autoDispatchService.confirmOrderAutoTask(id);
                return Result.ok("确认成功，已自动生成运输任务", null);
            } catch (IllegalStateException e) {
                return Result.fail(400, e.getMessage());
            }
        }

        // 「取消订单」级联路径：取消时联动取消关联运输任务（同事务）
        boolean cancelTransition = incomingStatus != null && incomingStatus == 4
                && existingOrder.getOrderStatus() != null && existingOrder.getOrderStatus() != 4;
        if (cancelTransition) {
            try {
                int n = autoDispatchService.cancelOrderCascade(id);
                return Result.ok(n > 0 ? "订单已取消，" + n + "个关联运输任务已同步取消" : "订单已取消", null);
            } catch (IllegalStateException e) {
                return Result.fail(400, e.getMessage());
            }
        }

        if (requestData.get("orderNo") != null) {
            existingOrder.setOrderNo((String) requestData.get("orderNo"));
        }

        Long supplierId = ConvertUtil.toLong(requestData.get("supplierId"));
        if (supplierId != null) {
            Supplier supplier = supplierService.getById(supplierId);
            if (supplier == null) {
                return Result.fail(400, "供应商不存在");
            }
            existingOrder.setSupplierId(supplierId);
        }

        Long warehouseId = ConvertUtil.toLong(requestData.get("warehouseId"));
        if (warehouseId != null) {
            Warehouse warehouse = warehouseService.getById(warehouseId);
            if (warehouse == null) {
                return Result.fail(400, "仓库不存在");
            }
            existingOrder.setWarehouseId(warehouseId);
        }

        // RQ-01：totalAmount 不再接收。订单总额 = Σ明细小计，由 OrderAmountService 维护，
        // 这里即便收到该字段也不落库，避免两条写入路径打架
        if (requestData.get("orderTime") != null) {
            existingOrder.setOrderTime(ConvertUtil.toLocalDateTime(requestData.get("orderTime")));
        }
        if (requestData.get("orderStatus") != null) {
            Integer toStatus = ConvertUtil.toInt(requestData.get("orderStatus"));
            Integer fromStatus = existingOrder.getOrderStatus();
            // BUG-130：补状态机白名单。任务（isValidTransition）与通关（LEGAL_TRANSITIONS）都已实现，
            // 采购单原先直接 set，导致已签收/已取消的订单可被改回待确认 → 重复确认、重复派车。
            // 0→1（确认）与 →4（取消）已在上方专属路径处理，此处约束剩余的直改。
            if (toStatus != null && fromStatus != null && !toStatus.equals(fromStatus)
                    && !isValidOrderTransition(fromStatus, toStatus)) {
                return Result.fail(400, String.format(
                        "非法状态流转：%d → %d（允许：0→1/4，1→2/4，2→3/1/4，3已签收与4已取消为终态）",
                        fromStatus, toStatus));
            }
            // BUG-143：订单状态是任务现实的派生——手动流转必须与关联任务一致，
            // 否则出现「订单运输中但任务待出发」这类矛盾（手工测试 S03 实测，运输任务一栏不联动）。
            // 任务状态只能由任务流转（司机端/后台任务操作）驱动，这里不反向联动任务，
            // 而是拦住制造矛盾的手动变更：
            if (toStatus != null && toStatus != 4 && existingOrder.getOrderNo() != null) {
                List<TransportTask> linked = transportTaskService.getByOrderNo(existingOrder.getOrderNo());
                if (toStatus == 2) {
                    boolean inTransit = linked != null && linked.stream().anyMatch(
                            t -> t.getTaskStatus() != null && t.getTaskStatus() == 1);
                    if (!inTransit) {
                        return Result.fail(400, "订单下无运输中的任务，不能标记为「运输中」——请先让关联任务出发（任务状态由任务流转驱动）");
                    }
                }
                if (toStatus == 3) {
                    boolean allCompleted = linked != null && !linked.isEmpty() && linked.stream().allMatch(
                            t -> t.getTaskStatus() != null && t.getTaskStatus() == 2);
                    if (!allCompleted) {
                        return Result.fail(400, linked == null || linked.isEmpty()
                                ? "订单下无运输任务，签收前需先创建并完成任务流转"
                                : "订单下仍有未完成的运输任务，不能标记为「已签收」");
                    }
                }
            }
            existingOrder.setOrderStatus(toStatus);
        }
        if (requestData.get("remark") != null) {
            existingOrder.setRemark((String) requestData.get("remark"));
        }
        if (requestData.get("currency") != null) {
            existingOrder.setCurrency((String) requestData.get("currency"));
        }

        return purchaseOrderService.update(existingOrder) > 0 ? Result.ok("更新成功", null) : Result.fail(500, "更新失败");
    }

    @RequirePermission("biz:write")

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        return purchaseOrderService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }

    /**
     * BUG-130：采购订单合法状态流转（与前端的 0待确认/1已确认/2运输中/3已签收/4已取消 对齐）
     * 0→1 确认、→4 取消；1→2 出发、→4 取消；2→3 到达、→1 任务取消回退、→4 取消；3/4 为终态。
     */
    private boolean isValidOrderTransition(int from, int to) {
        switch (from) {
            case 0:
                return to == 1 || to == 4;
            case 1:
                return to == 2 || to == 4;
            case 2:
                return to == 3 || to == 1 || to == 4;
            default:
                return false;   // 3 已签收、4 已取消：终态不可变更
        }
    }
}
