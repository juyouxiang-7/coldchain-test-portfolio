package com.example.coldchain.whitebox;

import com.example.coldchain.mapper.*;
import com.example.coldchain.pojo.TransportException;
import com.example.coldchain.service.TransportNoticeService;
import com.example.coldchain.service.impl.TransportExceptionServiceImpl;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;
import org.mockito.Mockito;

/**
 * 白盒单测 · F-01 异常处理状态机 + F-02 联动已读
 * 状态机：0→1/2，1→2，2 终态；关闭必填结果；关闭联动通知已读
 * 用 Mockito mock 掉 6 个外部依赖，只测状态机分支逻辑（不碰 DB）
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("白盒-F01 异常状态机")
class TransportExceptionStateMachineTest {

    @Mock private TransportExceptionMapper exceptionMapper;
    @Mock private TransportNoticeService noticeService;
    @Mock private TransportTaskMapper taskMapper;
    @Mock private VehicleMapper vehicleMapper;
    @Mock private DriverMapper driverMapper;
    @Mock private TemperatureMapper temperatureMapper;
    @InjectMocks private TransportExceptionServiceImpl service;

    private TransportException current;

    @BeforeEach
    void setUp() {
        current = new TransportException();
        current.setId(1L);
        current.setHandleStatus(0);
        // lenient: 拒绝类用例不会走到 update/getById，公共 stub 不必强制被用到
        Mockito.lenient().when(exceptionMapper.getById(1L)).thenReturn(current);
        Mockito.lenient().when(exceptionMapper.update(any())).thenReturn(1);
    }

    private TransportException patch(Integer target, String result) {
        TransportException p = new TransportException();
        p.setId(1L);
        p.setHandleStatus(target);
        p.setHandleResult(result);
        return p;
    }

    @Test
    @DisplayName("合法:0→1处理中")
    void legal_0_to_1() {
        assertEquals(1, service.update(patch(1, null)));
        verify(noticeService, never()).markReadByException(any());
    }

    @Test
    @DisplayName("合法:0→2已处理(带结果)并联动通知已读")
    void legal_0_to_2_marksNoticeRead() {
        assertEquals(1, service.update(patch(2, "已联系司机")));
        verify(noticeService).markReadByException(1L);
    }

    @Test
    @DisplayName("合法:1→2已处理")
    void legal_1_to_2() {
        current.setHandleStatus(1);
        assertEquals(1, service.update(patch(2, "处理完毕")));
    }

    @Test
    @DisplayName("非法:0→3拒绝")
    void illegal_0_to_3_rejected() {
        RuntimeException ex = assertThrows(RuntimeException.class,
                () -> service.update(patch(3, "x")));
        assertTrue(ex.getMessage().contains("非法状态迁移"));
        verify(exceptionMapper, never()).update(any());
    }

    @Test
    @DisplayName("终态:2→任意拒绝且文案固定")
    void terminal_2_rejectsAll() {
        current.setHandleStatus(2);
        RuntimeException ex = assertThrows(RuntimeException.class,
                () -> service.update(patch(1, "想回退")));
        assertEquals("已处理的异常不可变更", ex.getMessage());
        verify(exceptionMapper, never()).update(any());
    }

    @Test
    @DisplayName("关闭异常必须填处理结果")
    void close_requiresResult() {
        RuntimeException ex = assertThrows(RuntimeException.class,
                () -> service.update(patch(2, "   ")));
        assertTrue(ex.getMessage().contains("必须填写处理结果"));
        verify(exceptionMapper, never()).update(any());
        verify(noticeService, never()).markReadByException(any());
    }

    @Test
    @DisplayName("异常记录不存在时拒绝")
    void missingRecord_rejected() {
        when(exceptionMapper.getById(999L)).thenReturn(null);
        TransportException p = patch(1, null);
        p.setId(999L);
        RuntimeException ex = assertThrows(RuntimeException.class, () -> service.update(p));
        assertTrue(ex.getMessage().contains("不存在"));
    }

    @Test
    @DisplayName("null目标状态不触发状态机校验(允许只改结果)")
    void nullTarget_allowsResultOnlyUpdate() {
        assertEquals(1, service.update(patch(null, "补充备注")));
        verify(exceptionMapper).update(any());
    }
}
