package com.example.coldchain.whitebox;

import com.example.coldchain.mapper.TemperatureMapper;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.pojo.TransportException;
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
import org.mockito.InOrder;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.Mockito;

import java.math.BigDecimal;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

/**
 * 白盒单测 · 故障注入验证同事务原子性（遗留项批次④，观察项 TC-CHAIN-007 / TC-F02-009 的实证）
 *
 * TC-CHAIN-007：温度入库与越界异常生成在同一事务——异常生成失败时温度必须回滚
 * （集成层无法注入故障，单测层以 mock 抛异常验证"异常向上传播"，
 * 事务回滚由 TemperatureServiceImpl.add 的 @Transactional 保证）
 *
 * TC-F02-009：越界异常与告警通知在同一事务——通知写失败时链路整体失败
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("白盒-温度告警链故障注入原子性")
class TemperatureTransactionTest {

    @Mock private TemperatureMapper temperatureMapper;
    @Mock private TransportExceptionService transportExceptionService;
    @Mock private TransportNoticeService transportNoticeService;
    @Mock private TransportTaskService transportTaskService;
    @InjectMocks private TemperatureServiceImpl service;

    private Temperature outOfRange;

    @BeforeEach
    void setUp() {
        // 越界温度（闭区间 [2,8]，当前 20 → status=0 → 触发告警链）
        outOfRange = new Temperature();
        outOfRange.setTaskId("TK-1");
        outOfRange.setVehiclePlate("测试-01");
        outOfRange.setCurrentTemp(new BigDecimal("20"));
        outOfRange.setMinTemp(new BigDecimal("2"));
        outOfRange.setMaxTemp(new BigDecimal("8"));

        TransportTask task = new TransportTask();
        task.setId(1L);
        task.setTaskNo("TK-1");
        Mockito.lenient().when(transportTaskService.getByTaskNo("TK-1")).thenReturn(task);
        Mockito.lenient().when(temperatureMapper.insert(Mockito.any(Temperature.class))).thenReturn(1);
        Mockito.lenient().when(transportExceptionService.countOpenByType(1L, "温度异常")).thenReturn(0);
    }

    @Test
    @DisplayName("TC-CHAIN-007: 越界异常生成失败时温度不入库（异常向上抛出→事务回滚）")
    void tempInsert_rollsBack_whenExceptionPersistFails() {
        when(transportExceptionService.add(Mockito.any(TransportException.class)))
                .thenThrow(new RuntimeException("模拟：transport_exception 表写入失败"));

        // add 必须把异常抛出去（@Transactional 使温度 insert 一并回滚），不允许静默吞掉
        RuntimeException ex = assertThrows(RuntimeException.class, () -> service.add(outOfRange));
        assertTrue(ex.getMessage().contains("写入失败"));

        // 顺序断言：温度 insert 先于异常生成（同事务内的编排顺序）
        InOrder inOrder = inOrder(temperatureMapper, transportExceptionService);
        inOrder.verify(temperatureMapper).insert(Mockito.any(Temperature.class));
        inOrder.verify(transportExceptionService).add(Mockito.any(TransportException.class));
    }

    @Test
    @DisplayName("TC-F02-009: 告警通知写失败时链路整体失败（异常+通知同事务）")
    void tempInsert_rollsBack_whenNoticePersistFails() {
        when(transportExceptionService.add(Mockito.any(TransportException.class))).thenAnswer(inv -> {
            TransportException e = inv.getArgument(0);
            e.setId(99L); // 模拟 insert 回填主键，使 F-02 通知分支可达
            return 1;
        });
        doThrow(new RuntimeException("模拟：transport_notice 表写入失败"))
                .when(transportNoticeService)
                .createForException(Mockito.eq(99L), Mockito.eq(1L), Mockito.anyString());

        RuntimeException ex = assertThrows(RuntimeException.class, () -> service.add(outOfRange));
        assertTrue(ex.getMessage().contains("写入失败"));

        // 顺序断言：异常入库 → 通知写入（同一事务编排）
        InOrder inOrder = inOrder(transportExceptionService, transportNoticeService);
        inOrder.verify(transportExceptionService).add(Mockito.any(TransportException.class));
        inOrder.verify(transportNoticeService).createForException(Mockito.eq(99L), Mockito.eq(1L), Mockito.anyString());
    }
}
