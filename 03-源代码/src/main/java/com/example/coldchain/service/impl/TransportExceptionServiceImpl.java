package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.DriverMapper;
import com.example.coldchain.mapper.TemperatureMapper;
import com.example.coldchain.mapper.TransportExceptionMapper;
import com.example.coldchain.mapper.TransportTaskMapper;
import com.example.coldchain.mapper.VehicleMapper;
import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.pojo.TransportException;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.TransportExceptionService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * F-01 异常处理工作台：状态机校验（G1）+ 处理上下文派生（G2）
 */
@Service
public class TransportExceptionServiceImpl implements TransportExceptionService {

    /** 处理状态机：合法迁移表（G1） */
    private static final Map<Integer, List<Integer>> LEGAL_TRANSITIONS = new LinkedHashMap<>();
    static {
        // 0 未处理 → 1 处理中 / 2 已处理；1 处理中 → 2 已处理；2 已处理 → 终态（不允许再变）
        LEGAL_TRANSITIONS.put(0, Arrays.asList(1, 2));
        LEGAL_TRANSITIONS.put(1, Arrays.asList(2));
        LEGAL_TRANSITIONS.put(2, new ArrayList<>());
    }

    @Autowired
    private TransportExceptionMapper transportExceptionMapper;

    @Autowired
    private com.example.coldchain.service.TransportNoticeService transportNoticeService;

    @Autowired
    private TransportTaskMapper transportTaskMapper;

    @Autowired
    private VehicleMapper vehicleMapper;

    @Autowired
    private DriverMapper driverMapper;

    @Autowired
    private TemperatureMapper temperatureMapper;

    @Override
    public List<TransportException> listAll() {
        return transportExceptionMapper.listAll();
    }

    @Override
    public List<TransportException> listByTaskId(Long taskId) {
        return transportExceptionMapper.listByTaskId(taskId);
    }

    @Override
    public TransportException getById(Long id) {
        return transportExceptionMapper.getById(id);
    }

    @Override
    public int add(TransportException exception) {
        return transportExceptionMapper.insert(exception);
    }

    @Override
    @org.springframework.transaction.annotation.Transactional(rollbackFor = Exception.class)
    public int update(TransportException exception) {
        TransportException current = transportExceptionMapper.getById(exception.getId());
        if (current == null) {
            throw new RuntimeException("异常记录不存在：" + exception.getId());
        }
        // G1 状态机：非法迁移统一拒绝
        List<Integer> allowed = LEGAL_TRANSITIONS.getOrDefault(current.getHandleStatus(), new ArrayList<>());
        if (exception.getHandleStatus() != null && !allowed.contains(exception.getHandleStatus())) {
            if (current.getHandleStatus() == 2) {
                throw new RuntimeException("已处理的异常不可变更");
            }
            throw new RuntimeException("非法状态迁移：" + current.getHandleStatus() + " → " + exception.getHandleStatus());
        }
        // 迁移到已处理必须携带处理结果
        if (exception.getHandleStatus() != null && exception.getHandleStatus() == 2
                && (exception.getHandleResult() == null || exception.getHandleResult().trim().isEmpty())) {
            throw new RuntimeException("关闭异常前必须填写处理结果");
        }
        int rows = transportExceptionMapper.update(exception);
        // F-02 联动：异常被处理（→已处理）时，关联告警通知自动已读
        if (rows > 0 && exception.getHandleStatus() != null && exception.getHandleStatus() == 2) {
            transportNoticeService.markReadByException(exception.getId());
        }
        return rows;
    }

    /**
     * G2 信息派生：异常的处理上下文一次带出（任务/车辆/司机/温度概况），
     * 处理人由 Controller 侧从会话注入，前端不采集。
     */
    @Override
    public Map<String, Object> getContext(Long id) {
        TransportException exception = transportExceptionMapper.getById(id);
        if (exception == null) {
            throw new RuntimeException("异常记录不存在：" + id);
        }
        Map<String, Object> ctx = new HashMap<>();
        ctx.put("exception", exception);

        Map<String, Object> taskInfo = new HashMap<>();
        TransportTask task = exception.getTaskId() != null ? transportTaskMapper.getById(exception.getTaskId()) : null;
        if (task != null) {
            taskInfo.put("taskNo", task.getTaskNo());
            taskInfo.put("taskStatus", task.getTaskStatus());
            taskInfo.put("orderNo", task.getOrderNo());
            taskInfo.put("cargoType", task.getCargoType());
            taskInfo.put("requireTemp", task.getRequireTemp());
            Vehicle vehicle = task.getVehicleId() != null ? vehicleMapper.getById(task.getVehicleId()) : null;
            ctx.put("vehiclePlate", vehicle != null ? vehicle.getPlateNo() : null);
            Driver driver = task.getDriverId() != null ? driverMapper.getById(task.getDriverId()) : null;
            ctx.put("driverName", driver != null ? driver.getDriverName() : null);
        }
        ctx.put("task", taskInfo);

        // 温度概况（temperature.task_id 存字符串任务号——口径警告见 PRD 第 5.2 节）
        Map<String, Object> tempSummary = new HashMap<>();
        if (task != null) {
            List<Temperature> temps = temperatureMapper.searchByTaskId(task.getTaskNo());
            tempSummary.put("total", temps.size());
            long abnormal = temps.stream().filter(t -> t.getStatus() != null && t.getStatus() == 0).count();
            tempSummary.put("abnormal", abnormal);
            tempSummary.put("latest", temps.isEmpty() ? null : temps.get(temps.size() - 1));
        } else {
            tempSummary.put("total", 0);
            tempSummary.put("abnormal", 0);
            tempSummary.put("latest", null);
        }
        ctx.put("tempSummary", tempSummary);
        return ctx;
    }

    @Override
    public int countOpenByType(Long taskId, String exceptionType) {
        return transportExceptionMapper.countOpenByType(taskId, exceptionType);
    }
}
