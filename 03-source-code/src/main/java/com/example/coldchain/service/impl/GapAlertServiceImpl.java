package com.example.coldchain.service.impl;

import com.example.coldchain.pojo.TransportException;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.service.GapAlertService;
import com.example.coldchain.service.TemperatureService;
import com.example.coldchain.service.TransportExceptionService;
import com.example.coldchain.service.TransportTaskService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.List;

/**
 * G6 温控断档自动告警实现
 * 阈值可配置：coldchain.gap-alert.hours（默认 6 小时）
 */
@Service
public class GapAlertServiceImpl implements GapAlertService {

    private static final Logger log = LoggerFactory.getLogger(GapAlertServiceImpl.class);

    @Value("${coldchain.gap-alert.hours:6}")
    private double thresholdHours;

    @Autowired
    private TransportTaskService taskService;

    @Autowired
    private TemperatureService temperatureService;

    @Autowired
    private TransportExceptionService transportExceptionService;

    @Override
    public boolean isGap(Long taskId, String taskNo, LocalDateTime actualStartTime) {
        // 基准：最后一条温控记录时间；无温控记录时回退出发时间
        LocalDateTime base = temperatureService.getLatestRecordTime(taskNo);
        if (base == null) {
            base = actualStartTime;
        }
        if (base == null) {
            return false; // 未真正出发，不判断档
        }
        return Duration.between(base, LocalDateTime.now()).toMinutes() > thresholdHours * 60;
    }

    @Override
    public void scanAndAlert() {
        // 仅运输中任务参与告警（已完成/已取消不告警）
        List<TransportTask> tasks = taskService.listAll();
        int created = 0;
        for (TransportTask t : tasks) {
            if (t.getTaskStatus() == null || t.getTaskStatus() != 1) {
                continue;
            }
            // 同一任务已有未处理断档单 → 跳过，不重复生成
            if (transportExceptionService.countOpenByType(t.getId(), GAP_TYPE) > 0) {
                continue;
            }
            if (!isGap(t.getId(), t.getTaskNo(), t.getActualStartTime())) {
                continue;
            }
            TransportException ex = new TransportException();
            ex.setTaskId(t.getId());
            ex.setExceptionType(GAP_TYPE);
            ex.setExceptionDesc("运输任务超过断档阈值 " + thresholdHours + " 小时无温控数据，请检查司机与车载设备");
            ex.setHandleStatus(0);
            ex.setExceptionTime(LocalDateTime.now());
            if (transportExceptionService.add(ex) > 0) {
                created++;
                log.warn("[温控断档] 任务 {}({}) 断档超 {}h，已生成异常单 #{}",
                        t.getTaskNo(), t.getId(), thresholdHours, ex.getId());
            }
        }
        if (created > 0) {
            log.info("[温控断档] 本轮扫描新增 {} 条断档异常单", created);
        }
    }
}
