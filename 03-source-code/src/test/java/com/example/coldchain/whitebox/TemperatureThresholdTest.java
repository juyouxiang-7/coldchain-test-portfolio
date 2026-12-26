package com.example.coldchain.whitebox;

import com.example.coldchain.mapper.TemperatureMapper;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.service.TransportExceptionService;
import com.example.coldchain.service.TransportNoticeService;
import com.example.coldchain.service.TransportTaskService;
import com.example.coldchain.service.impl.TemperatureServiceImpl;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.Mockito;

import java.math.BigDecimal;
import java.time.LocalDateTime;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

/**
 * 白盒单测 · 温控阈值判定 + G4 补录时间 + F-02 越界联动
 * 覆盖：min>=max 拒绝、范围内 status=1、越界 status=0 且建异常单+通知、
 *       空 taskId 拒绝、taskNo 不存在拒绝、补录 recordTime 不被覆盖
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("白盒-温控阈值判定")
class TemperatureThresholdTest {

    @Mock private TemperatureMapper temperatureMapper;
    @Mock private TransportTaskService transportTaskService;
    @Mock private TransportExceptionService transportExceptionService;
    @Mock private TransportNoticeService transportNoticeService;
    @InjectMocks private TemperatureServiceImpl service;

    private TransportTask task;

    @BeforeEach
    void setUp() {
        task = new TransportTask();
        task.setId(100L);
        task.setTaskNo("TK-TEST-001");
        Mockito.lenient().when(transportTaskService.getByTaskNo("TK-TEST-001")).thenReturn(task);
        Mockito.lenient().when(temperatureMapper.insert(any())).thenReturn(1);
    }

    private Temperature temp(String cur, String min, String max) {
        Temperature t = new Temperature();
        t.setTaskId("TK-TEST-001");
        t.setCurrentTemp(new BigDecimal(cur));
        if (min != null) t.setMinTemp(new BigDecimal(min));
        if (max != null) t.setMaxTemp(new BigDecimal(max));
        return t;
    }

    @Test
    @DisplayName("范围内温度 status=1 且不建异常单")
    void inRange_statusNormal_noException() {
        Temperature t = temp("5.0", "2", "8");
        assertEquals(1, service.add(t));
        assertEquals(1, t.getStatus());
        verify(transportExceptionService, never()).add(any());
    }

    @Test
    @DisplayName("边界值:恰等于min和max均正常")
    void boundary_minAndMax_areNormal() {
        Temperature lo = temp("2.0", "2", "8");
        Temperature hi = temp("8.0", "2", "8");
        service.add(lo); service.add(hi);
        assertEquals(1, lo.getStatus());
        assertEquals(1, hi.getStatus());
    }

    @Test
    @DisplayName("越界(高于max) status=0 且建异常单")
    void aboveMax_statusAbnormal_createsException() {
        Temperature t = temp("25.0", "2", "8");
        assertEquals(1, service.add(t));
        assertEquals(0, t.getStatus());
        verify(transportExceptionService).add(any());
    }

    @Test
    @DisplayName("越界(低于min) status=0")
    void belowMin_statusAbnormal() {
        Temperature t = temp("0.0", "2", "8");
        service.add(t);
        assertEquals(0, t.getStatus());
    }

    @Test
    @DisplayName("min>=max 区间非法拒绝(BUG-35)")
    void invalidRange_rejected() {
        RuntimeException ex = assertThrows(RuntimeException.class,
                () -> service.add(temp("5", "8", "2")));
        assertTrue(ex.getMessage().contains("温度区间非法"));
        verify(temperatureMapper, never()).insert(any());
    }

    @Test
    @DisplayName("空任务号拒绝(BUG-36)")
    void blankTaskNo_rejected() {
        Temperature t = temp("5", "2", "8");
        t.setTaskId("  ");
        RuntimeException ex = assertThrows(RuntimeException.class, () -> service.add(t));
        assertTrue(ex.getMessage().contains("不能为空"));
    }

    @Test
    @DisplayName("任务号不存在拒绝")
    void unknownTaskNo_rejected() {
        Temperature t = temp("5", "2", "8");
        t.setTaskId("TK-NOT-EXIST");
        RuntimeException ex = assertThrows(RuntimeException.class, () -> service.add(t));
        assertTrue(ex.getMessage().contains("不存在"));
    }

    @Test
    @DisplayName("G4:补录recordTime保留,不被now覆盖")
    void backfill_recordTime_preserved() {
        Temperature t = temp("5", "2", "8");
        LocalDateTime historical = LocalDateTime.of(2026, 11, 20, 10, 30);
        t.setRecordTime(historical);
        service.add(t);
        assertEquals(historical, t.getRecordTime(), "补录时间应原样保留");
    }

    @Test
    @DisplayName("未传recordTime自动填当前时间")
    void noRecordTime_filledWithNow() {
        Temperature t = temp("5", "2", "8");
        LocalDateTime before = LocalDateTime.now().minusSeconds(1);
        service.add(t);
        assertNotNull(t.getRecordTime());
        assertFalse(t.getRecordTime().isBefore(before), "应自动填当前时间");
    }

    @Test
    @DisplayName("无阈值时默认status=1")
    void noThreshold_defaultsNormal() {
        Temperature t = temp("5", null, null);
        service.add(t);
        assertEquals(1, t.getStatus());
    }
}
