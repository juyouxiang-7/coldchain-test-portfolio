package com.example.coldchain.scheduler;

import com.example.coldchain.service.GapAlertService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/**
 * G6 温控断档定时扫描（每分钟一轮，应用启动 30 秒后首轮）
 * 阈值：coldchain.gap-alert.hours（application.properties 可配，默认 6）
 */
@Component
public class GapAlertScheduler {

    private static final Logger log = LoggerFactory.getLogger(GapAlertScheduler.class);

    @Autowired
    private GapAlertService gapAlertService;

    @Scheduled(fixedDelay = 60_000, initialDelay = 30_000)
    public void scan() {
        try {
            gapAlertService.scanAndAlert();
        } catch (Exception e) {
            log.error("[温控断档] 扫描失败：{}", e.getMessage(), e);
        }
    }
}
