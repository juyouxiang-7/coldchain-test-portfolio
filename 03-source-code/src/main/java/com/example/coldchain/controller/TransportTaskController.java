package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.TransportRoute;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.service.DriverService;
import com.example.coldchain.service.DriverMessageService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.service.TaskFlowService;
import com.example.coldchain.service.TransportRouteService;
import com.example.coldchain.service.TransportTaskService;
import com.example.coldchain.service.VehicleService;
import com.example.coldchain.util.ConvertUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/task")

public class TransportTaskController {
    @Autowired
    private TransportTaskService taskService;

    @Autowired
    private TransportRouteService routeService;

    @Autowired
    private VehicleService vehicleService;

    @Autowired
    private DriverService driverService;

    @Autowired
    private DriverMessageService driverMessageService;

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private TaskFlowService taskFlowService;

    /**
     * 校验任务关联的外键必填且真实存在（route_id/vehicle_id/driver_id 为 NOT NULL，
     * 缺失会触发数据库约束冲突变成 500，这里前置为 400 业务提示）
     * @return 校验失败文案，null 表示通过
     */
    private String validateRefs(Long routeId, Long vehicleId, Long driverId) {
        if (routeId == null || vehicleId == null || driverId == null) {
            return "运输路线、车辆、司机为必填项";
        }
        if (routeService.getById(routeId) == null) {
            return "运输路线不存在";
        }
        if (vehicleService.getById(vehicleId) == null) {
            return "车辆不存在";
        }
        if (driverService.getById(driverId) == null) {
            return "司机不存在";
        }
        return null;
    }

    /**
     * REL-058：订单号是逻辑关联（transport_task.order_no 无外键指向 purchase_order.order_no），
     * 必须业务层校验——否则任务挂在不存在的订单上：出发时订单状态静默不流转、溯源按
     * task_no↔order_no 断链、订单维度统计无处归属。允许为空（存量无订单任务），一旦传值必须存在。
     */
    private String validateOrderNo(String orderNo) {
        if (orderNo == null || orderNo.trim().isEmpty()) {
            return null;
        }
        return purchaseOrderService.getByOrderNo(orderNo.trim()) == null
                ? "订单编号不存在：" + orderNo : null;
    }

    /**
     * BUG-92：通关司机 / 通关车辆为可选引用，一旦传值必须存在。
     * 原 validateRefs 只覆盖 route/vehicle/driver 三个核心引用，customs 两个漏校验，非法 ID 直接撞外键返回 500。
     */
    private String validateCustomsRefs(Long customsDriverId, Long customsVehicleId) {
        if (customsDriverId != null && driverService.getById(customsDriverId) == null) {
            return "通关司机不存在：" + customsDriverId;
        }
        if (customsVehicleId != null && vehicleService.getById(customsVehicleId) == null) {
            return "通关车辆不存在：" + customsVehicleId;
        }
        return null;
    }

    @GetMapping("/list")
    public Result<List<TransportTask>> list(){
        return Result.ok(taskService.listAll());
    }

    @GetMapping("/{id}")
    public Result<TransportTask> getById(@PathVariable Long id){
        return Result.ok(taskService.getById(id));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody Map<String, Object> requestData) {
        TransportTask task = new TransportTask();

        // 自动生成任务编号
        String taskNo = "TK" + System.currentTimeMillis();
        task.setTaskNo(taskNo);

        task.setRouteId(ConvertUtil.toLong(requestData.get("routeId")));
        task.setVehicleId(ConvertUtil.toLong(requestData.get("vehicleId")));
        task.setDriverId(ConvertUtil.toLong(requestData.get("driverId")));
        task.setCustomsDriverId(ConvertUtil.toLong(requestData.get("customsDriverId")));
        task.setCustomsVehicleId(ConvertUtil.toLong(requestData.get("customsVehicleId")));
        task.setOrderNo((String) requestData.get("orderNo"));
        task.setCargoType((String) requestData.get("cargoType"));
        task.setRequireTemp(ConvertUtil.toBigDecimal(requestData.get("requireTemp")));
        task.setPlanStartTime(ConvertUtil.toLocalDateTime(requestData.get("planStartTime")));
        task.setPlanEndTime(ConvertUtil.toLocalDateTime(requestData.get("planEndTime")));
        task.setTaskStatus(ConvertUtil.toInt(requestData.get("taskStatus")));
        task.setRemark((String) requestData.get("remark"));

        String validateMsg = validateRefs(task.getRouteId(), task.getVehicleId(), task.getDriverId());
        if (validateMsg != null) {
            return Result.fail(400, validateMsg);
        }
        String customsMsg = validateCustomsRefs(task.getCustomsDriverId(), task.getCustomsVehicleId());
        if (customsMsg != null) {
            return Result.fail(400, customsMsg);
        }
        // REL-058：订单号必存在（逻辑关联无外键）
        String orderMsg = validateOrderNo(task.getOrderNo());
        if (orderMsg != null) {
            return Result.fail(400, orderMsg);
        }

        // BUG-55：停用/维护中的路线不可被新任务引用（用户手测发现）
        TransportRoute routeForCreate = routeService.getById(task.getRouteId());
        if (routeForCreate.getRouteStatus() == null || routeForCreate.getRouteStatus() != 1) {
            return Result.fail(400, "运输路线已停用或维护中，不可引用，请先启用路线");
        }

        // 任务状态枚举校验（BUG-37）：新增只允许 0 待出发，非法值一律拒绝
        if (task.getTaskStatus() == null) {
            task.setTaskStatus(StatusConstants.TASK_CREATED);
        } else if (task.getTaskStatus() != StatusConstants.TASK_CREATED) {
            return Result.fail(400, "新增任务状态只能为 0（待出发）");
        }

        return taskService.add(task) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody Map<String, Object> requestData) {
        TransportTask task = new TransportTask();
        task.setId(ConvertUtil.toLong(requestData.get("id")));
        task.setRouteId(ConvertUtil.toLong(requestData.get("routeId")));
        task.setVehicleId(ConvertUtil.toLong(requestData.get("vehicleId")));
        task.setDriverId(ConvertUtil.toLong(requestData.get("driverId")));
        task.setCustomsDriverId(ConvertUtil.toLong(requestData.get("customsDriverId")));
        task.setCustomsVehicleId(ConvertUtil.toLong(requestData.get("customsVehicleId")));
        task.setOrderNo((String) requestData.get("orderNo"));
        task.setCargoType((String) requestData.get("cargoType"));
        task.setRequireTemp(ConvertUtil.toBigDecimal(requestData.get("requireTemp")));
        task.setPlanStartTime(ConvertUtil.toLocalDateTime(requestData.get("planStartTime")));
        task.setPlanEndTime(ConvertUtil.toLocalDateTime(requestData.get("planEndTime")));
        task.setTaskStatus(ConvertUtil.toInt(requestData.get("taskStatus")));
        task.setRemark((String) requestData.get("remark"));

        String validateMsg = validateRefs(task.getRouteId(), task.getVehicleId(), task.getDriverId());
        if (validateMsg != null) {
            return Result.fail(400, validateMsg);
        }
        String customsMsgU = validateCustomsRefs(task.getCustomsDriverId(), task.getCustomsVehicleId());
        if (customsMsgU != null) {
            return Result.fail(400, customsMsgU);
        }
        // REL-058：改单同样校验订单号（换了单号也要真实存在）
        String orderMsgU = validateOrderNo(task.getOrderNo());
        if (orderMsgU != null) {
            return Result.fail(400, orderMsgU);
        }

        // 状态机校验：0-待出发 →1/3；1-运输中 →2/3；2-已完成、3-已取消为终态不可再变（审查 BUG-16）
        TransportTask current = taskService.getById(task.getId());
        if (current == null) {
            return Result.fail(400, "任务不存在");
        }
        // BUG-55：更换路线时新路线必须启用；沿用旧路线不拦截，避免停用路线锁死存量任务编辑
        if (task.getRouteId() != null && !task.getRouteId().equals(current.getRouteId())) {
            TransportRoute newRoute = routeService.getById(task.getRouteId());
            if (newRoute == null || newRoute.getRouteStatus() == null || newRoute.getRouteStatus() != 1) {
                return Result.fail(400, "运输路线已停用或维护中，不可引用，请先启用路线");
            }
        }
        if (!isValidTransition(current.getTaskStatus(), task.getTaskStatus())) {
            return Result.fail(400, String.format("非法状态流转：%d → %d（允许：0→1/3，1→2/3，终态不可变更）",
                    current.getTaskStatus(), task.getTaskStatus()));
        }

        // F1：状态落库 + 订单/温控/报关联动统一走事务（TaskFlowService）
        Integer toStatus = task.getTaskStatus() != null ? task.getTaskStatus() : current.getTaskStatus();
        // G5：流转前捕获原状态（transitionTask 会原地改写 current.taskStatus）
        Integer statusBefore = current.getTaskStatus();
        try {
            taskFlowService.transitionTask(task, current, toStatus);
        } catch (IllegalStateException e) {
            return Result.fail(400, e.getMessage());
        }

        // G5：任务变更通知司机（取消 / 车辆改派 / 路线变更）
        Long notifyDriver = task.getDriverId() != null ? task.getDriverId() : current.getDriverId();
        if (notifyDriver != null) {
            if (toStatus == 3 && statusBefore != null && statusBefore != 3) {
                driverMessageService.send(notifyDriver, current.getId(), "任务已取消",
                        "您的任务 " + current.getTaskNo() + " 已被调度员取消，请查看详情，无需前往执行。");
            }
            if (task.getVehicleId() != null && !task.getVehicleId().equals(current.getVehicleId())) {
                driverMessageService.send(notifyDriver, current.getId(), "任务车辆已改派",
                        "您的任务 " + current.getTaskNo() + " 车辆已更换，请在详情中确认新车牌信息。");
            }
            if (task.getRouteId() != null && !task.getRouteId().equals(current.getRouteId())) {
                driverMessageService.send(notifyDriver, current.getId(), "任务路线已变更",
                        "您的任务 " + current.getTaskNo() + " 运输路线已调整，请在详情中查看新路线。");
            }
        }

        return Result.ok("修改成功", null);
    }

    /** 合法状态流转：保持原值、0→1、0→3、1→2、1→3 */
    private boolean isValidTransition(Integer from, Integer to) {
        if (from == null || to == null || from.intValue() == to.intValue()) {
            return true;
        }
        return (from == 0 && (to == 1 || to == 3)) || (from == 1 && (to == 2 || to == 3));
    }

    @RequirePermission("biz:write")

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id){
        return taskService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
