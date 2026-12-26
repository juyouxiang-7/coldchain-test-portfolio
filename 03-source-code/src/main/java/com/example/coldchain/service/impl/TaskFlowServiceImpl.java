package com.example.coldchain.service.impl;

import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.pojo.TransportRoute;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.AutoDispatchService;
import com.example.coldchain.service.CustomsDeclarationService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.service.TaskFlowService;
import com.example.coldchain.service.TemperatureService;
import com.example.coldchain.service.TransportRouteService;
import com.example.coldchain.service.TransportTaskService;
import com.example.coldchain.service.VehicleService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.List;

/**
 * 任务流转实现（F1：@Transactional 保证状态落库与联动原子性）
 */
@Service
public class TaskFlowServiceImpl implements TaskFlowService {

    private static final Logger log = LoggerFactory.getLogger(TaskFlowServiceImpl.class);

    @Autowired
    private TransportTaskService taskService;

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private TemperatureService temperatureService;

    @Autowired
    private VehicleService vehicleService;

    @Autowired
    private TransportRouteService routeService;

    @Autowired
    private AutoDispatchService autoDispatchService;

    @Autowired
    private CustomsDeclarationService customsDeclarationService;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void transitionTask(TransportTask updatePayload, TransportTask current, Integer toStatus) {
        Integer from = current.getTaskStatus() != null ? current.getTaskStatus() : StatusConstants.TASK_CREATED;
        Integer to = toStatus != null ? toStatus : from;

        if (from.intValue() == to.intValue()) {
            // 无状态变化：仅更新业务字段
            updateOrThrow(updatePayload);
            return;
        }

        if (from == 0 && to == 1) {
            updatePayload.setTaskStatus(StatusConstants.TASK_IN_TRANSIT);
            updatePayload.setActualStartTime(LocalDateTime.now());
            updateOrThrow(updatePayload);
            current.setTaskStatus(1);
            onDepart(current);
        } else if (from == 1 && to == 2) {
            // G7 + BUG-140（口径A）+ BUG-145（E2E 链路探针实测缺口，2026-11-22）：
            // 「没有通关放行不得进行下一步」——订单存在时，完成签收的必要条件是
            // 报关单**存在且全部放行(2)**。首版豁免了「无报关单」分支（报关单可人工补录），
            // 链路探针实测：删掉报关单后任务照样完成、订单照样签收——豁免把整个门禁架空。
            // 正常链路确认订单时 ensureDeclaration 会预生成报关单，无报关单只出现在
            // 补录失败/被删的异常场景，恰恰是最需要拦截的场景。人工补录口径保留为
            // 「先补录报关单 → 走完通关 → 再完成」，而不是「没有也能过」。
            // 判空必须 trim 后非空（2026-11-23 结项回归发现）：B 端前端提交 `form.orderNo || null`，
            // 但 API 直调可能传 ""；只用 `!= null` 判会把空串当成「有关联订单」，
            // 手工作业任务（无订单号）走到 1→2 会被误拦「订单无报关单」。空串语义等同 null。
            if (current.getOrderNo() != null && !current.getOrderNo().trim().isEmpty()) {
                List<com.example.coldchain.pojo.CustomsDeclaration> cds =
                        customsDeclarationService.getByOrderNo(current.getOrderNo());
                if (cds == null || cds.isEmpty()) {
                    throw new IllegalStateException("订单无报关单，货物不允许完成签收——请先补录报关单并完成通关流程");
                }
                for (com.example.coldchain.pojo.CustomsDeclaration cd : cds) {
                    Integer cs = cd.getCustomsStatus();
                    if (cs == null || cs != com.example.coldchain.common.CustomsStatusRule.RELEASED) {
                        String why = (cs != null && cs == com.example.coldchain.common.CustomsStatusRule.REJECTED)
                                ? "报关受阻（查验不合格被驳回）"
                                : "通关未放行（当前状态：" + com.example.coldchain.common.CustomsStatusRule.text(
                                        cs == null ? 0 : cs) + "）";
                        throw new IllegalStateException(why + "，货物不允许完成签收，请先完成通关流程");
                    }
                }
            }
            updatePayload.setTaskStatus(StatusConstants.TASK_COMPLETED);
            updatePayload.setActualEndTime(LocalDateTime.now());
            updateOrThrow(updatePayload);
            current.setTaskStatus(2);
            onArrive(current);
        } else if (to == 3) {
            updatePayload.setTaskStatus(StatusConstants.TASK_CANCELLED);
            updateOrThrow(updatePayload);
            current.setTaskStatus(3);
            onTaskCancelled(current);
        } else {
            // 状态机安全网：调用方未前置校验时在此兜底，整体回滚
            throw new IllegalStateException(String.format("非法状态流转：%d → %d（允许：0→1/3，1→2/3，终态不可变更）", from, to));
        }
    }

    private void updateOrThrow(TransportTask payload) {
        if (taskService.update(payload) <= 0) {
            throw new IllegalStateException("任务状态更新失败");
        }
    }

    /** 出发联动：订单→运输中 + 首条温控 + 报关兜底 + 车辆→在途 */
    private void onDepart(TransportTask task) {
        syncOrderStatus(task.getOrderNo(), 1);
        createDepartureTemperatureRecord(task);
        syncVehicleStatus(task, StatusConstants.VEHICLE_EN_ROUTE);
        try {
            autoDispatchService.ensureDeclaration(task.getOrderNo());
        } catch (Exception ignore) { /* 报关单可人工补录，不阻断出发 */ }
    }

    /** 完成联动：订单→已签收 + 车辆→空闲 */
    private void onArrive(TransportTask task) {
        syncOrderStatus(task.getOrderNo(), 2);
        syncVehicleStatus(task, StatusConstants.VEHICLE_IDLE);
    }

    /** 取消联动：运输中的订单回退已确认 + 车辆→空闲 */
    private void onTaskCancelled(TransportTask task) {
        syncOrderStatus(task.getOrderNo(), 3);
        syncVehicleStatus(task, StatusConstants.VEHICLE_IDLE);
    }

    /**
     * BUG-87：车辆状态与任务生命周期联动（原实现全项目只有 Excel 导入会写 vehicle_status，
     * 导致车辆一旦为「在途」永不释放，自动排程可用车被逐单吃光）。
     * 注意：必须「先判断再改」——VehicleService.update 抛出的异常会把当前事务标记为
     * rollback-only，即使外层 catch 住也会整体回滚（探针实测 400 Transaction rolled back）。
     */
    private void syncVehicleStatus(TransportTask task, int target) {
        if (task.getVehicleId() == null) {
            return;
        }
        if (target == StatusConstants.VEHICLE_IDLE) {
            List<TransportTask> all = taskService.listAll();
            boolean busy = all != null && all.stream().anyMatch(t ->
                    t.getVehicleId() != null && t.getVehicleId().equals(task.getVehicleId())
                            && t.getId() != null && !t.getId().equals(task.getId())
                            && t.getTaskStatus() != null
                            && (t.getTaskStatus() == StatusConstants.TASK_CREATED
                            || t.getTaskStatus() == StatusConstants.TASK_IN_TRANSIT));
            if (busy) {
                log.info("[车辆联动] 任务 {} 结束时车辆 {} 仍被其他进行中任务占用，保持原状态",
                        task.getTaskNo(), task.getVehicleId());
                return;
            }
        }
        Vehicle v = new Vehicle();
        v.setId(task.getVehicleId());
        v.setVehicleStatus(target);
        vehicleService.update(v);
    }

    /**
     * 任务状态变化联动订单：
     * 出发(→1) 订单 0/1→2；完成(→2) 订单 →3 已签收；取消(→3) 订单 2→1 回退
     */
    private void syncOrderStatus(String orderNo, Integer toStatus) {
        if (orderNo == null || orderNo.isEmpty()) {
            return;
        }
        PurchaseOrder order = purchaseOrderService.getByOrderNo(orderNo);
        if (order == null || order.getOrderStatus() == null || order.getOrderStatus() == 4) {
            return; // 无关联订单或订单已取消，不联动
        }
        if (toStatus == 1 && (order.getOrderStatus() == 1 || order.getOrderStatus() == 0)) {
            order.setOrderStatus(2);
            purchaseOrderService.update(order);
        } else if (toStatus == 2) {
            // BUG-146：任务完成不再自动签收——签收是客户的确认动作（H5「确认收货」按钮），
            // 任务完成后订单停在「运输中（已送达待收货）」，由 C 端 /c/order/{id}/receive 驱动 2→3。
            // 原实现订单被自动标已签收，客户收货确认环节整个缺失（用户 2026-11-22 指出）。
            // 防御：任务完成时订单还挂在 1（确认未出发同步的漏网）则补推到 2。
            if (order.getOrderStatus() == 1) {
                order.setOrderStatus(2);
                purchaseOrderService.update(order);
            }
        } else if (toStatus == 3 && order.getOrderStatus() == 2) {
            order.setOrderStatus(1);
            purchaseOrderService.update(order);
        }
    }

    /** 出发时自动登记首条温控记录 */
    private void createDepartureTemperatureRecord(TransportTask task) {
        if (task.getTaskNo() == null) {
            return;
        }
        Temperature record = new Temperature();
        record.setTaskId(task.getTaskNo()); // temperature.task_id 存任务编号（表设计约定）
        record.setVehiclePlate(task.getVehiclePlateNo());
        record.setCurrentTemp(task.getRequireTemp() != null ? task.getRequireTemp() : BigDecimal.ZERO);
        // BUG-144：合格区间统一取任务要求 requireTemp ± 2°C（原用车辆温区，与司机上报/手工录入口径混杂）
        if (task.getRequireTemp() != null) {
            java.math.BigDecimal tol = new java.math.BigDecimal("2");
            record.setMinTemp(task.getRequireTemp().subtract(tol));
            record.setMaxTemp(task.getRequireTemp().add(tol));
        } else {
            Vehicle vehicle0 = task.getVehicleId() != null ? vehicleService.getById(task.getVehicleId()) : null;
            record.setMinTemp(vehicle0 != null ? vehicle0.getTempMin() : null);
            record.setMaxTemp(vehicle0 != null ? vehicle0.getTempMax() : null);
        }
        record.setStatus(StatusConstants.TEMP_NORMAL);
        record.setRecordTime(LocalDateTime.now());
        TransportRoute route = task.getRouteId() != null ? routeService.getById(task.getRouteId()) : null;
        record.setLocation((route != null && route.getStartPoint() != null ? route.getStartPoint() : "起点") + "（出发）");
        record.setRemark("任务出发自动登记");
        temperatureService.add(record);
    }
}
