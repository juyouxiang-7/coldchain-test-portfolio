package com.example.coldchain.service.impl;

import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.Goods;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.PurchaseOrderItem;
import com.example.coldchain.pojo.TransportRoute;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.AutoDispatchService;
import com.example.coldchain.service.CustomsDeclarationService;
import com.example.coldchain.service.DriverMessageService;
import com.example.coldchain.service.DriverService;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.PurchaseOrderItemService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.service.TransportRouteService;
import com.example.coldchain.service.TransportTaskService;
import com.example.coldchain.service.VehicleService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.List;

/**
 * 订单确认自动排运输任务：
 * 路线 = 启用路线的第一条；车辆 = 闲置且温控范围覆盖货物标准温度；司机 = 在岗（active）
 * 任一资源缺失则整体失败（事务回滚，订单保持待确认），返回具体原因
 */
@Service
public class AutoDispatchServiceImpl implements AutoDispatchService {

    private static final org.slf4j.Logger log = org.slf4j.LoggerFactory.getLogger(AutoDispatchServiceImpl.class);

    private static final DateTimeFormatter TASK_NO_FMT = DateTimeFormatter.ofPattern("yyyyMMddHHmmssSSS");
    private static final int DEFAULT_DURATION_HOURS = 24; // 路线无预计耗时时的兜底
    /** 单号自增序列：与毫秒时间戳组合，保证同毫秒并发生成不撞号（BUG-161：秒级时间戳+随机数撞 uq_declaration_no） */
    private static final java.util.concurrent.atomic.AtomicInteger NO_SEQ = new java.util.concurrent.atomic.AtomicInteger(0);

    /** 生成业务单号：前缀 + 毫秒时间戳 + 4 位循环序列（同进程内并发不重复） */
    public static String nextNo(String prefix) {
        return prefix + LocalDateTime.now().format(TASK_NO_FMT)
                + String.format("%04d", Math.floorMod(NO_SEQ.getAndIncrement(), 10000));
    }

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private PurchaseOrderItemService purchaseOrderItemService;

    @Autowired
    private GoodsService goodsService;

    @Autowired
    private TransportRouteService transportRouteService;

    @Autowired
    private VehicleService vehicleService;

    @Autowired
    private DriverService driverService;

    @Autowired
    private TransportTaskService transportTaskService;

    @Autowired
    private CustomsDeclarationService customsDeclarationService;

    @Autowired
    private DriverMessageService driverMessageService;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public TransportTask confirmOrderAutoTask(Long orderId) {
        PurchaseOrder order = purchaseOrderService.getById(orderId);
        if (order == null) {
            throw new IllegalStateException("订单不存在");
        }
        // 状态机：只有待确认订单可以走「确认」
        if (order.getOrderStatus() == null || order.getOrderStatus() != 0) {
            throw new IllegalStateException("仅待确认订单可以执行确认操作");
        }
        // 结算校验：未支付订单不能确认（先款后货）
        if (order.getPaymentStatus() == null || order.getPaymentStatus() != 1) {
            throw new IllegalStateException("订单尚未支付，不能确认。请客户先完成支付");
        }
        // 已有任务不重复生成
        List<TransportTask> existing = transportTaskService.getByOrderNo(order.getOrderNo());
        if (existing != null && !existing.isEmpty()) {
            throw new IllegalStateException("该订单已存在运输任务，不能重复生成");
        }

        // 货物信息：取订单明细第一个商品
        List<PurchaseOrderItem> items = purchaseOrderItemService.listByOrderNo(order.getOrderNo());
        if (items == null || items.isEmpty()) {
            throw new IllegalStateException("订单无商品明细，无法安排运输");
        }
        Goods goods = goodsService.getById(items.get(0).getGoodsId());
        BigDecimal requireTemp = (goods != null && goods.getStandardTemp() != null)
                ? goods.getStandardTemp() : BigDecimal.ZERO;
        String cargoType = (goods != null && goods.getGoodsName() != null)
                ? goods.getGoodsName() : "冷链货物";

        // 1. 路线：启用中的第一条
        TransportRoute route = null;
        for (TransportRoute r : transportRouteService.listAll()) {
            if (r.getRouteStatus() != null && r.getRouteStatus() == 1) {
                route = r;
                break;
            }
        }
        if (route == null) {
            throw new IllegalStateException("无启用中的运输路线，请先在「运输路线」中启用一条");
        }

        // 2. 车辆：闲置 + 温控范围覆盖货物标准温度
        Vehicle vehicle = null;
        for (Vehicle v : vehicleService.listAll()) {
            if (v.getVehicleStatus() == null || v.getVehicleStatus() != 0) {
                continue; // 非闲置
            }
            if (v.getTempMin() != null && requireTemp.compareTo(v.getTempMin()) < 0) {
                continue; // 低于车辆温控下限
            }
            if (v.getTempMax() != null && requireTemp.compareTo(v.getTempMax()) > 0) {
                continue; // 高于车辆温控上限
            }
            vehicle = v;
            break;
        }
        if (vehicle == null) {
            throw new IllegalStateException("无满足温控要求(" + requireTemp + "°C)的闲置车辆，请先在「车辆管理」中释放车辆");
        }

        // 3. 司机：在岗（active，BUG-65 归一化口径）
        Driver driver = null;
        for (Driver d : driverService.listAll()) {
            if (StatusConstants.isActiveDriver(d.getStatus())) {
                driver = d;
                break;
            }
        }
        if (driver == null) {
            throw new IllegalStateException("无在岗司机，请先在「司机管理」中安排司机上岗");
        }

        // 3b. 入境段中国司机：在岗且国籍=中国（跨境交接必须由中方司机接管）
        Driver customsDriver = null;
        for (Driver d : driverService.listAll()) {
            if (StatusConstants.isActiveDriver(d.getStatus()) && "中国".equals(d.getNationality())
                    && !d.getId().equals(driver.getId())) {
                customsDriver = d;
                break;
            }
        }
        if (customsDriver == null) {
            throw new IllegalStateException("无在岗中国司机担任入境段驾驶，请先在「司机管理」中安排中国司机上岗");
        }

        // 3c. 入境段车辆：闲置且不与跨境段同一台（入境段由中方车辆接管中国境内运输）
        Vehicle customsVehicle = null;
        for (Vehicle v : vehicleService.listAll()) {
            if (v.getVehicleStatus() != null && v.getVehicleStatus() == 0
                    && !v.getId().equals(vehicle.getId())) {
                customsVehicle = v;
                break;
            }
        }
        if (customsVehicle == null) {
            throw new IllegalStateException("无第二台闲置车辆担任入境段运输，请先在「车辆管理」中释放车辆");
        }

        // 4. 生成任务：T + 毫秒时间戳 + 3 位循环序列（同毫秒并发不撞号，BUG-161）
        TransportTask task = new TransportTask();
        task.setTaskNo(nextNo("T"));
        task.setRouteId(route.getId());
        task.setVehicleId(vehicle.getId());
        task.setDriverId(driver.getId());
        task.setCustomsDriverId(customsDriver.getId());
        task.setCustomsVehicleId(customsVehicle.getId());
        task.setOrderNo(order.getOrderNo());
        task.setCargoType(cargoType);
        task.setRequireTemp(requireTemp);
        LocalDateTime now = LocalDateTime.now();
        task.setPlanStartTime(now);
        int hours = route.getExpectedDuration() != null ? route.getExpectedDuration() : DEFAULT_DURATION_HOURS;
        task.setPlanEndTime(now.plusHours(hours));
        task.setTaskStatus(0); // 待出发，后续由 B 端任务页流转
        task.setRemark("订单确认自动生成（境外段:" + driver.getDriverName() + "/" + vehicle.getPlateNo()
                + " 入境段:" + customsDriver.getDriverName() + "/" + customsVehicle.getPlateNo()
                + " 路线:" + route.getRouteName() + "）");

        if (transportTaskService.add(task) <= 0) {
            throw new IllegalStateException("运输任务写入失败");
        }

        // 5. 同事务：订单状态 0 → 1（已确认）
        order.setOrderStatus(1);
        if (purchaseOrderService.update(order) <= 0) {
            throw new IllegalStateException("订单状态更新失败");
        }

        // 6. 同事务：自动预生成跨境报关单（货名/货值从订单与商品取，状态待报关）
        ensureDeclaration(order.getOrderNo());

        return task;
    }

    /** 确保订单存在报关单（幂等）：货名取商品、origin 取供应商、货值取订单金额 */
    @Override
    public void ensureDeclaration(String orderNo) {
        if (orderNo == null || orderNo.isEmpty()) {
            return;
        }
        List<com.example.coldchain.pojo.CustomsDeclaration> existed = customsDeclarationService.getByOrderNo(orderNo);
        if (existed != null && !existed.isEmpty()) {
            return;
        }
        PurchaseOrder order = purchaseOrderService.getByOrderNo(orderNo);
        if (order == null) {
            return;
        }
        Goods goods = null;
        List<com.example.coldchain.pojo.PurchaseOrderItem> items = purchaseOrderItemService.listByOrderNo(orderNo);
        if (items != null && !items.isEmpty()) {
            goods = goodsService.getById(items.get(0).getGoodsId());
        }
        createDeclarationForOrder(order, goods);
    }

    /** 确认订单时自动生成报关单（幂等：已有该订单号的报关单则跳过） */
    private void createDeclarationForOrder(PurchaseOrder order, Goods goods) {
        List<com.example.coldchain.pojo.CustomsDeclaration> existed = customsDeclarationService.getByOrderNo(order.getOrderNo());
        if (existed != null && !existed.isEmpty()) {
            return;
        }
        com.example.coldchain.pojo.CustomsDeclaration declaration = new com.example.coldchain.pojo.CustomsDeclaration();
        declaration.setOrderNo(order.getOrderNo());
        declaration.setDeclarationNo(nextNo("CD"));
        declaration.setCargoName(goods != null ? goods.getGoodsName() : "冷链货物");
        declaration.setOrigin(order.getSupplierName() != null ? order.getSupplierName() : "东南亚");
        declaration.setValue(order.getTotalAmount());
        declaration.setPort("磨憨口岸");
        declaration.setCustomsStatus(0); // 待报关
        declaration.setDeclareTime(LocalDateTime.now());
        declaration.setRemark("订单确认自动生成");
        customsDeclarationService.add(declaration);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int cancelOrderCascade(Long orderId) {
        PurchaseOrder order = purchaseOrderService.getById(orderId);
        if (order == null) {
            throw new IllegalStateException("订单不存在");
        }
        if (order.getOrderStatus() != null && order.getOrderStatus() == 4) {
            throw new IllegalStateException("订单已是取消状态，不能重复取消");
        }
        // 已签收订单不允许取消
        if (order.getOrderStatus() != null && order.getOrderStatus() == 3) {
            throw new IllegalStateException("订单已签收，不能取消");
        }

        // 联动取消：待出发/运输中的任务 → 已取消
        int cancelled = 0;
        List<TransportTask> tasks = transportTaskService.getByOrderNo(order.getOrderNo());
        if (tasks != null) {
            for (TransportTask t : tasks) {
                Integer s = t.getTaskStatus();
                if (s != null && (s == 0 || s == 1)) {
                    t.setTaskStatus(3);
                    String base = t.getRemark() != null ? t.getRemark() : "";
                    t.setRemark((base.isEmpty() ? "" : base + "；") + "订单取消联动取消");
                    transportTaskService.update(t);
                    releaseVehicle(t.getVehicleId()); // BUG-87：任务作废后释放车辆
                    // BUG-85：与任务接口取消口径一致，级联作废同样通知司机，避免司机按原计划空驶
                    driverMessageService.send(t.getDriverId(), t.getId(), "订单已取消",
                            "您的任务 " + t.getTaskNo() + " 所属订单已被取消，任务已作废，请勿前往执行。");
                    cancelled++;
                }
            }
        }

        order.setOrderStatus(4);
        // 已支付订单取消 → 自动转已退款
        if (order.getPaymentStatus() != null && order.getPaymentStatus() == 1) {
            order.setPaymentStatus(2);
        }
        if (purchaseOrderService.update(order) <= 0) {
            throw new IllegalStateException("订单状态更新失败");
        }
        return cancelled;
    }

    /**
     * BUG-87：任务作废后释放车辆。必须「先判断再改」：仍被其他进行中任务占用时直接跳过，
     * 不能靠 catch——VehicleService 抛异常会把当前事务标记 rollback-only，导致整单取消回滚。
     */
    private void releaseVehicle(Long vehicleId) {
        if (vehicleId == null) {
            return;
        }
        List<TransportTask> all = transportTaskService.listAll();
        boolean busy = all != null && all.stream().anyMatch(t ->
                t.getVehicleId() != null && t.getVehicleId().equals(vehicleId)
                        && t.getTaskStatus() != null
                        && (t.getTaskStatus() == 0 || t.getTaskStatus() == 1));
        if (busy) {
            log.info("[车辆联动] 取消订单时车辆 {} 仍被其他进行中任务占用，保持原状态", vehicleId);
            return;
        }
        Vehicle v = new Vehicle();
        v.setId(vehicleId);
        v.setVehicleStatus(0);
        vehicleService.update(v);
    }
}
