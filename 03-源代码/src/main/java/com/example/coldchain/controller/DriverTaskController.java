package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.pojo.TransportException;
import com.example.coldchain.pojo.TransportRoute;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.DriverMessageService;
import com.example.coldchain.service.TaskFlowService;
import com.example.coldchain.service.TemperatureService;
import com.example.coldchain.service.TransportExceptionService;
import com.example.coldchain.service.TransportRouteService;
import com.example.coldchain.service.TransportTaskService;
import com.example.coldchain.service.VehicleService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 司机端 H5 接口（/m/driver/**，RoleInterceptor 校验 loginDriver）
 * 核心安全边界：司机只能看到/操作 driverId 等于自己的任务
 */
@RestController
@RequestMapping("/m/driver")
public class DriverTaskController {

    @Autowired
    private TransportTaskService taskService;

    @Autowired
    private VehicleService vehicleService;

    @Autowired
    private TransportRouteService routeService;

    @Autowired
    private TaskFlowService taskFlowService;

    @Autowired
    private TemperatureService temperatureService;

    @Autowired
    private TransportExceptionService transportExceptionService;

    @Autowired
    private DriverMessageService driverMessageService;

    /** G5：我的消息列表（仅本人，新的在前） */
    @GetMapping("/messages")
    public Result<List<Map<String, Object>>> myMessages(HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        List<com.example.coldchain.pojo.DriverMessage> list = driverMessageService.listByDriverId(driverId);
        List<Map<String, Object>> data = new ArrayList<>();
        for (com.example.coldchain.pojo.DriverMessage m : list) {
            Map<String, Object> item = new HashMap<>();
            item.put("id", m.getId());
            item.put("taskId", m.getTaskId());
            item.put("title", m.getTitle());
            item.put("content", m.getContent());
            item.put("isRead", m.getIsRead());
            item.put("createTime", m.getCreateTime());
            data.add(item);
        }
        return Result.ok(data);
    }

    /** G5：未读消息数（红点） */
    @GetMapping("/messages/unread-count")
    public Result<Map<String, Object>> unreadCount(HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        Map<String, Object> data = new HashMap<>();
        data.put("count", driverMessageService.countUnread(driverId));
        return Result.ok(data);
    }

    /** G5：标记消息已读（仅本人消息） */
    @PostMapping("/messages/{id}/read")
    public Result<Void> markRead(@PathVariable Long id, HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        return driverMessageService.markRead(id, driverId) > 0 ? Result.ok("已读", null)
                : Result.fail(404, "消息不存在或无权操作");
    }

    /** 我的任务列表（按状态过滤，状态不传返回全部）F3：SQL 按归属司机查询 */
    @GetMapping("/tasks")
    public Result<List<Map<String, Object>>> myTasks(@RequestParam(required = false) Integer taskStatus,
                                                     HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        List<TransportTask> all = taskService.listByDriverId(driverId, taskStatus);
        List<Map<String, Object>> data = new ArrayList<>();
        for (TransportTask t : all) {
            Map<String, Object> item = new HashMap<>();
            item.put("id", t.getId());
            item.put("taskNo", t.getTaskNo());
            item.put("cargoType", t.getCargoType());
            item.put("requireTemp", t.getRequireTemp());
            item.put("taskStatus", t.getTaskStatus());
            item.put("orderNo", t.getOrderNo());
            item.put("routeName", t.getRouteName());
            item.put("startPoint", t.getStartPoint());
            item.put("endPoint", t.getEndPoint());
            item.put("vehiclePlateNo", t.getVehiclePlateNo());
            item.put("planStartTime", t.getPlanStartTime());
            item.put("planEndTime", t.getPlanEndTime());
            item.put("actualStartTime", t.getActualStartTime());
            item.put("actualEndTime", t.getActualEndTime());
            data.add(item);
        }
        return Result.ok(data);
    }

    /** 任务详情（含温控区间、站点列表供上报选择） */
    @GetMapping("/task/{id}")
    public Result<Map<String, Object>> taskDetail(@PathVariable Long id, HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        TransportTask task = taskService.getById(id);
        if (task == null) {
            return Result.fail(404, "任务不存在");
        }
        if (!driverId.equals(task.getDriverId())) {
            return Result.fail(403, "无权查看该任务");
        }

        // 车辆用于兜底温控区间（任务未配置要求温度时）
        Vehicle vehicle = task.getVehicleId() != null ? vehicleService.getById(task.getVehicleId()) : null;
        // 站点列表取路线起终点（waypoints 存节点ID，此处不展开节点名）
        List<String> nodes = new ArrayList<>();
        TransportRoute route = task.getRouteId() != null ? routeService.getById(task.getRouteId()) : null;
        if (route != null) {
            if (route.getStartPoint() != null) nodes.add(route.getStartPoint());
            if (route.getEndPoint() != null) nodes.add(route.getEndPoint());
        }

        Map<String, Object> data = new HashMap<>();
        data.put("id", task.getId());
        data.put("taskNo", task.getTaskNo());
        data.put("cargoType", task.getCargoType());
        data.put("requireTemp", task.getRequireTemp());
        data.put("taskStatus", task.getTaskStatus());
        data.put("orderNo", task.getOrderNo());
        data.put("routeName", task.getRouteName());
        data.put("startPoint", task.getStartPoint());
        data.put("endPoint", task.getEndPoint());
        data.put("vehiclePlateNo", task.getVehiclePlateNo());
        // BUG-174：温控区间唯一事实源 = 任务要求温度 requireTemp ± 2°C（与 TemperatureServiceImpl.add 判定一致）；
        // 原实现取车辆温区，H5 展示/越界预提醒与实际落库判定不一致（显示正常却判异常，或显示越界却落正常）
        java.math.BigDecimal rangeMin = vehicle != null ? vehicle.getTempMin() : null;
        java.math.BigDecimal rangeMax = vehicle != null ? vehicle.getTempMax() : null;
        if (task.getRequireTemp() != null) {
            java.math.BigDecimal tol = new java.math.BigDecimal("2");
            rangeMin = task.getRequireTemp().subtract(tol);
            rangeMax = task.getRequireTemp().add(tol);
        }
        data.put("minTemp", rangeMin);
        data.put("maxTemp", rangeMax);
        data.put("planStartTime", task.getPlanStartTime());
        data.put("planEndTime", task.getPlanEndTime());
        data.put("actualStartTime", task.getActualStartTime());
        data.put("actualEndTime", task.getActualEndTime());
        data.put("remark", task.getRemark());
        data.put("nodes", nodes);
        return Result.ok(data);
    }

    /** 出发确认：仅本人任务，状态 0→1，联动订单/首条温控/报关兜底 */
    @PostMapping("/task/{id}/depart")
    public Result<Void> depart(@PathVariable Long id, HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        TransportTask task = taskService.getById(id);
        if (task == null) {
            return Result.fail(404, "任务不存在");
        }
        if (!driverId.equals(task.getDriverId())) {
            return Result.fail(403, "无权操作该任务");
        }
        if (task.getTaskStatus() == null || task.getTaskStatus() != 0) {
            return Result.fail(400, "仅待出发任务可以执行出发操作");
        }
        // F1：状态落库与联动同事务
        TransportTask payload = new TransportTask();
        payload.setId(task.getId());
        try {
            taskFlowService.transitionTask(payload, task, 1);
        } catch (IllegalStateException e) {
            return Result.fail(400, e.getMessage());
        }
        return Result.ok("出发成功，已自动登记首条温控", null);
    }

    /** 到达确认：仅本人任务，状态 1→2；有关联订单时订单置「待客户确认收货」（BUG-146 起不再自动签收） */
    @PostMapping("/task/{id}/arrive")
    public Result<Void> arrive(@PathVariable Long id, HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        TransportTask task = taskService.getById(id);
        if (task == null) {
            return Result.fail(404, "任务不存在");
        }
        if (!driverId.equals(task.getDriverId())) {
            return Result.fail(403, "无权操作该任务");
        }
        if (task.getTaskStatus() == null || task.getTaskStatus() != 1) {
            return Result.fail(400, "仅运输中任务可以执行到达操作");
        }
        // F1：状态落库与联动同事务
        TransportTask payload = new TransportTask();
        payload.setId(task.getId());
        try {
            taskFlowService.transitionTask(payload, task, 2);
        } catch (IllegalStateException e) {
            return Result.fail(400, e.getMessage());
        }
        // BUG-148：文案按有无关联订单分支——无订单任务不存在签收，BUG-146 后订单也不再自动签收
        boolean hasOrder = task.getOrderNo() != null && !task.getOrderNo().trim().isEmpty();
        return Result.ok(hasOrder ? "到达成功，订单待客户确认收货" : "到达成功", null);
    }

    /**
     * 温控上报：仅本人任务且运输中才可报（任务未出发不能有温控数据）
     * 温控范围取车辆值，越界由 TemperatureService 自动生成异常单
     */
    @PostMapping("/temperature")
    public Result<Map<String, Object>> reportTemperature(@RequestBody Map<String, Object> body, HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        Long taskId = toLong(body.get("taskId"));
        if (taskId == null) {
            return Result.fail(400, "缺少任务ID");
        }
        TransportTask task = taskService.getById(taskId);
        if (task == null) {
            return Result.fail(404, "任务不存在");
        }
        if (!driverId.equals(task.getDriverId())) {
            return Result.fail(403, "无权操作该任务");
        }
        if (task.getTaskStatus() == null || task.getTaskStatus() != 1) {
            return Result.fail(400, "仅运输中任务可以上报温控");
        }

        Object tempObj = body.get("currentTemp");
        if (tempObj == null) {
            return Result.fail(400, "缺少当前温度");
        }
        java.math.BigDecimal currentTemp;
        try {
            currentTemp = new java.math.BigDecimal(tempObj.toString().trim());
        } catch (NumberFormatException e) {
            return Result.fail(400, "温度格式非法");
        }

        // BUG-121：司机端湿度上报支持——湿度为可选采集项（null/空串放行，历史行为不变）；
        // 0~100 值域校验与「湿度异常」告警链复用 TemperatureServiceImpl.validateHumidity / checkHumidityAndAlert，
        // 校验失败抛 RuntimeException 由全局异常处理器映射 400（与后台 temperature.html 录入口径一致）
        Object humObj = body.get("currentHumidity");
        java.math.BigDecimal currentHumidity = null;
        if (humObj != null && !String.valueOf(humObj).trim().isEmpty()) {
            try {
                currentHumidity = new java.math.BigDecimal(String.valueOf(humObj).trim());
            } catch (NumberFormatException e) {
                return Result.fail(400, "湿度格式非法");
            }
        }

        Vehicle vehicle = task.getVehicleId() != null ? vehicleService.getById(task.getVehicleId()) : null;
        if (vehicle == null) {
            return Result.fail(400, "任务未关联车辆，无法上报温控");
        }

        Temperature record = new Temperature();
        record.setTaskId(task.getTaskNo());
        record.setVehiclePlate(vehicle.getPlateNo());
        record.setCurrentTemp(currentTemp);
        // BUG-144：合格区间统一取任务要求 requireTemp ± 2°C（原用车辆温区，与出发登记/手工录入口径混杂）
        if (task.getRequireTemp() != null) {
            java.math.BigDecimal tol = new java.math.BigDecimal("2");
            record.setMinTemp(task.getRequireTemp().subtract(tol));
            record.setMaxTemp(task.getRequireTemp().add(tol));
        } else {
            record.setMinTemp(vehicle.getTempMin());
            record.setMaxTemp(vehicle.getTempMax());
        }
        record.setStatus(StatusConstants.TEMP_NORMAL); // add() 内部会按范围重判
        // G4：补录支持——可选登记时间，默认当前；未来时间拒绝；溯源按 record_time 正序自然插入
        LocalDateTime recordTime = LocalDateTime.now();
        if (body.get("recordTime") instanceof String && !((String) body.get("recordTime")).trim().isEmpty()) {
            try {
                recordTime = LocalDateTime.parse(((String) body.get("recordTime")).trim().replace(" ", "T"));
            } catch (Exception e) {
                return Result.fail(400, "登记时间格式非法（应为 yyyy-MM-dd HH:mm）");
            }
            if (recordTime.isAfter(LocalDateTime.now().plusMinutes(5))) {
                return Result.fail(400, "登记时间不能晚于当前时间（补录仅支持历史时间点）");
            }
        }
        record.setRecordTime(recordTime);
        record.setLocation((String) body.get("location"));
        record.setRemark((String) body.get("remark"));
        record.setCurrentHumidity(currentHumidity); // BUG-121：可选湿度，服务层校验+越界告警
        if (temperatureService.add(record) <= 0) {
            return Result.fail(500, "温控上报失败");
        }

        boolean abnormal = record.getStatus() != null && record.getStatus() == 0;
        Map<String, Object> data = new HashMap<>();
        data.put("recordId", record.getId());
        data.put("abnormal", abnormal);
        return Result.ok(abnormal ? "上报成功：温度越界，已自动生成异常单" : "温控上报成功", data);
    }

    /** 异常上报：仅本人任务，类型限定枚举 */
    @PostMapping("/exception")
    public Result<Map<String, Object>> reportException(@RequestBody Map<String, Object> body, HttpServletRequest request) {
        Long driverId = currentDriverId(request);
        Long taskId = toLong(body.get("taskId"));
        if (taskId == null) {
            return Result.fail(400, "缺少任务ID");
        }
        TransportTask task = taskService.getById(taskId);
        if (task == null) {
            return Result.fail(404, "任务不存在");
        }
        if (!driverId.equals(task.getDriverId())) {
            return Result.fail(403, "无权操作该任务");
        }

        String type = (String) body.get("exceptionType");
        String desc = (String) body.get("exceptionDesc");
        List<String> allowed = java.util.Arrays.asList("车辆故障", "延时", "温度异常", "通关异常", "其他");
        if (type == null || !allowed.contains(type)) {
            return Result.fail(400, "异常类型非法，允许：" + allowed);
        }
        if (desc == null || desc.trim().isEmpty()) {
            return Result.fail(400, "异常描述不能为空");
        }

        TransportException exception = new TransportException();
        exception.setTaskId(task.getId());
        exception.setExceptionType(type);
        exception.setExceptionDesc(desc.trim());
        exception.setHandleStatus(0);
        exception.setExceptionTime(LocalDateTime.now());
        if (transportExceptionService.add(exception) <= 0) {
            return Result.fail(500, "异常上报失败");
        }

        Map<String, Object> data = new HashMap<>();
        data.put("exceptionId", exception.getId());
        return Result.ok("异常上报成功，等待后台处理", data);
    }

    private Long currentDriverId(HttpServletRequest request) {
        HttpSession session = request.getSession();
        Object v = session.getAttribute("loginDriver");
        return v instanceof Long ? (Long) v : null;
    }

    private Long toLong(Object v) {
        if (v == null) return null;
        if (v instanceof Number) return ((Number) v).longValue();
        try {
            return Long.parseLong(v.toString().trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
