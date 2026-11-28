package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.TemperatureMapper;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.pojo.TransportException;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.util.HumidityStandard;
import com.example.coldchain.service.TemperatureService;
import com.example.coldchain.service.TransportExceptionService;
import com.example.coldchain.service.TransportTaskService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.List;

@Service
public class TemperatureServiceImpl implements TemperatureService {

    /** 温控异常对应的上报异常类型（transport_exception.exception_type） */
    private static final String EXCEPTION_TYPE_TEMPERATURE = "温度异常";

    /** 湿度越界异常类型（遗留项批次⑥：湿度启用，与温度异常按类型独立去重） */
    private static final String EXCEPTION_TYPE_HUMIDITY = "湿度异常";

    @Autowired
    private TemperatureMapper temperatureMapper;

    @Autowired
    private TransportTaskService transportTaskService;

    @Autowired
    private TransportExceptionService transportExceptionService;

    @Autowired
    private com.example.coldchain.service.TransportNoticeService transportNoticeService;

    @Override
    public List<Temperature> listAll() {
        return temperatureMapper.listAll();
    }

    @Override
    public Temperature getById(Long id) {
        return temperatureMapper.getById(id);
    }

    /**
     * 新增温控记录；判定为异常（status=0）时自动生成一条未处理的运输异常，
     * 打通"温度越界 → 上报 → 处理"业务闭环（审查 BUG-15）
     */
    @Override
    @Transactional(rollbackFor = Exception.class)
    public int add(Temperature temperature) {
        validateTempRange(temperature);
        validateHumidity(temperature);
        // BUG-144：合格区间唯一事实源 = 任务要求温度 requireTemp ± 2°C。
        // 原实现区间由各写入端自定（出发登记用车辆温区、司机上报用车辆温区、后台手工随意填），
        // 同一任务的记录 min/max 口径混杂 → 判定、告警文案、图表合格区间互相矛盾（手工测试 S01/S03 实测）。
        // 任务有要求温度时强制覆盖传入区间；无要求温度时保留传入的成对区间（validateTempRange 已校验）。
        TransportTask refTask = validateTaskRef(temperature.getTaskId());
        applyRequirementRange(temperature, refTask);
        // BUG-107：补录时间不允许晚于当前（含 1 分钟时钟容差），
        // 原实现只判断 null 后填 now，未来时间可入库 → 看板/曲线出现「未来的温度」
        if (temperature.getRecordTime() != null
                && temperature.getRecordTime().isAfter(LocalDateTime.now().plusMinutes(1))) {
            throw new RuntimeException("补录时间（recordTime）不能晚于当前时间");
        }
        // G4：补录允许携带历史登记时间；未传时默认当前
        if (temperature.getRecordTime() == null) {
            temperature.setRecordTime(LocalDateTime.now());
        }

        // 根据货物要求温度判断异常（requireTemp ± 2°C 为正常范围）
        if (temperature.getMinTemp() != null && temperature.getMaxTemp() != null) {
            if (temperature.getCurrentTemp().compareTo(temperature.getMinTemp()) >= 0
                    && temperature.getCurrentTemp().compareTo(temperature.getMaxTemp()) <= 0) {
                temperature.setStatus(1);
            } else {
                temperature.setStatus(0);
            }
        } else {
            temperature.setStatus(1);
        }

        // 温度上报幂等键（遗留项批次②，R8 TC-IDEM-002 归档项）：
        // (task_id, vehicle_plate, record_time) 唯一索引兜底，同车同刻重试被拦截
        try {
            int rows = temperatureMapper.insert(temperature);
            if (temperature.getStatus() != null && temperature.getStatus() == 0) {
                createTransportException(temperature);
            }
            // 湿度启用（遗留项批次⑥）：湿度越界独立生成「湿度异常」，走既有告警链
            checkHumidityAndAlert(temperature);
            return rows;
        } catch (org.springframework.dao.DuplicateKeyException e) {
            throw new RuntimeException("该任务/车辆在同一时刻已存在温度记录（上报去重），请勿重复提交");
        }
    }

    /** 阈值区间校验：minTemp 必须小于 maxTemp，否则判定逻辑失义（BUG-35） */
    private void validateTempRange(Temperature temperature) {
        // 区间必须成对提供（遗留项批次①）：仅传一个边界会让闭区间判定失义，
        // 自动补齐（缺省当 ±∞）语义危险，成对要求最明确（BUG-35 的兄弟校验）
        boolean hasMin = temperature.getMinTemp() != null;
        boolean hasMax = temperature.getMaxTemp() != null;
        if (hasMin != hasMax) {
            throw new RuntimeException("温度区间需成对提供：minTemp 与 maxTemp 必须同时给出");
        }
        if (hasMin && temperature.getMinTemp().compareTo(temperature.getMaxTemp()) >= 0) {
            throw new RuntimeException("温度区间非法：minTemp 必须小于 maxTemp");
        }
    }

    /**
     * 湿度值域校验（遗留项批次⑥）：录入 0~100%（物理口径），非法直接 400。
     * null 放行（湿度为可选采集项，历史记录无湿度不追溯）。
     */
    private void validateHumidity(Temperature temperature) {
        Double h = temperature.getCurrentHumidity() == null
                ? null : temperature.getCurrentHumidity().doubleValue();
        if (h != null && (h < 0 || h > 100)) {
            throw new RuntimeException("湿度非法：currentHumidity 须在 0~100%（当前 " + h + "）");
        }
    }

    /**
     * 湿度越界判定与告警（遗留项批次⑥，对齐前端 temperature.html getHumidityStandard）：
     * 按任务货物类型解析湿度标准区间，越界生成「湿度异常」（同任务同类型未处理去重，
     * 复用温度告警链的通知与处置闭环）。湿度不篡改温度 status（温度曲线语义保持纯净）。
     */
    private void checkHumidityAndAlert(Temperature temperature) {
        Double h = temperature.getCurrentHumidity() == null
                ? null : temperature.getCurrentHumidity().doubleValue();
        if (h == null) {
            return;
        }
        TransportTask task = transportTaskService.getByTaskNo(temperature.getTaskId().trim());
        if (task == null || !HumidityStandard.isOutOfRange(h, task.getCargoType())) {
            return;
        }
        // 同任务同类型未处理去重（与温度告警同口径，处置后新越界重新告警）
        if (transportExceptionService.countOpenByType(task.getId(), EXCEPTION_TYPE_HUMIDITY) > 0) {
            return;
        }
        int[] std = HumidityStandard.of(task.getCargoType());
        TransportException exception = new TransportException();
        exception.setTaskId(task.getId());
        exception.setExceptionType(EXCEPTION_TYPE_HUMIDITY);
        exception.setExceptionDesc(String.format("湿度越界：当前 %.1f%%，货物标准 [%d%%, %d%%]（任务号 %s）",
                h, std[0], std[1], temperature.getTaskId()));
        exception.setHandleStatus(0);
        exception.setExceptionTime(LocalDateTime.now());
        transportExceptionService.add(exception);

        // F-02 同族：湿度异常同事务写告警通知
        if (transportNoticeService != null && exception.getId() != null) {
            transportNoticeService.createForException(exception.getId(), task.getId(),
                    String.format("任务 %s 湿度越界：当前 %.1f%%，标准 [%d%%, %d%%]，请及时处置",
                            temperature.getTaskId(), h, std[0], std[1]));
        }
    }

    /** 任务编号必须真实存在，防止告警链静默丢失（BUG-36）；返回任务供合格区间派生（BUG-144） */
    private TransportTask validateTaskRef(String taskNo) {
        if (taskNo == null || taskNo.trim().isEmpty()) {
            throw new RuntimeException("任务编号（taskId）不能为空");
        }
        TransportTask task = transportTaskService.getByTaskNo(taskNo.trim());
        if (task == null) {
            throw new RuntimeException("任务编号不存在：" + taskNo);
        }
        return task;
    }

    /**
     * BUG-144：按任务要求温度统一合格区间（requireTemp ± 2°C，与下方注释口径一致）。
     * 任务无要求温度时不动记录区间（保留写入端传入值，validateTempRange 已保证成对合法）。
     */
    private void applyRequirementRange(Temperature temperature, TransportTask task) {
        if (task == null || task.getRequireTemp() == null) {
            return;
        }
        java.math.BigDecimal tol = new java.math.BigDecimal("2");
        temperature.setMinTemp(task.getRequireTemp().subtract(tol));
        temperature.setMaxTemp(task.getRequireTemp().add(tol));
    }

    /** 温度越界时自动上报运输异常；task_id 存的是任务编号（taskNo），需换算为数值主键（审查 BUG-22 的兼容处理） */
    private void createTransportException(Temperature temperature) {
        String taskNo = temperature.getTaskId();
        if (taskNo == null || taskNo.trim().isEmpty()) {
            return;
        }
        TransportTask task = transportTaskService.getByTaskNo(taskNo.trim());
        if (task == null) {
            return;
        }
        // 告警洪泛限频（遗留项批次②，R8 TC-EDGE-002 归档项）：
        // 同任务同类型已存在未处理异常时不重复生成，只记录温度数据本身；
        // 处理人处置完毕（handle_status=2）后新的越界会重新告警
        if (transportExceptionService.countOpenByType(task.getId(), EXCEPTION_TYPE_TEMPERATURE) > 0) {
            return;
        }
        TransportException exception = new TransportException();
        exception.setTaskId(task.getId());
        exception.setExceptionType(EXCEPTION_TYPE_TEMPERATURE);
        exception.setExceptionDesc(String.format("温度越界：当前 %s°C，正常范围 [%s, %s] °C（任务号 %s）",
                temperature.getCurrentTemp(), temperature.getMinTemp(), temperature.getMaxTemp(), taskNo));
        exception.setHandleStatus(0);
        exception.setExceptionTime(LocalDateTime.now());
        transportExceptionService.add(exception);

        // F-02：越界异常生成同事务写告警通知（内容含任务号与超温值）
        if (transportNoticeService != null && exception.getId() != null) {
            transportNoticeService.createForException(exception.getId(), task.getId(),
                    String.format("任务 %s 温控越界：当前 %s°C，正常范围 [%s, %s]°C，请及时处置",
                            taskNo, temperature.getCurrentTemp(), temperature.getMinTemp(), temperature.getMaxTemp()));
        }
    }

    @Override
    public int update(Temperature temperature) {
        validateTempRange(temperature);
        // BUG-101 兜底：区间存在时必须有当前温度，否则判定逻辑会 NPE（原实现抛 400 空文案，无法定位）
        if (temperature.getMinTemp() != null && temperature.getMaxTemp() != null
                && temperature.getCurrentTemp() == null) {
            throw new RuntimeException("当前温度（currentTemp）不能为空");
        }
        // 重新判断状态
        if (temperature.getMinTemp() != null && temperature.getMaxTemp() != null) {
            if (temperature.getCurrentTemp().compareTo(temperature.getMinTemp()) >= 0
                    && temperature.getCurrentTemp().compareTo(temperature.getMaxTemp()) <= 0) {
                temperature.setStatus(1);
            } else {
                temperature.setStatus(0);
            }
        }
        return temperatureMapper.update(temperature);
    }

    @Override
    public int delete(Long id) {
        return temperatureMapper.delete(id);
    }

    @Override
    public List<Temperature> searchByTaskId(String taskId) {
        return temperatureMapper.searchByTaskId(taskId);
    }

    @Override
    public List<Temperature> searchByStatus(Integer status) {
        return temperatureMapper.searchByStatus(status);
    }

    @Override
    public List<Temperature> searchByConditions(String taskId, Integer status, String vehiclePlate) {
        // RQ-02：AND 语义组合过滤
        return temperatureMapper.searchByConditions(taskId, status, vehiclePlate);
    }

    @Override
    public List<Temperature> searchByVehiclePlate(String vehiclePlate) {
        return temperatureMapper.searchByVehiclePlate(vehiclePlate);
    }

    @Override
    public java.time.LocalDateTime getLatestRecordTime(String taskNo) {
        return temperatureMapper.getLatestRecordTime(taskNo);
    }
}