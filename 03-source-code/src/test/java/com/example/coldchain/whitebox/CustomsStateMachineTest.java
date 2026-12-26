package com.example.coldchain.whitebox;

import com.example.coldchain.common.Result;
import com.example.coldchain.controller.CustomsApiController;
import com.example.coldchain.pojo.CustomsDeclaration;
import com.example.coldchain.service.CustomsDeclarationService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.ArgumentCaptor;

import java.util.HashMap;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import org.mockito.Mockito;

/**
 * 白盒单测 · G7 报关状态机
 * 0待报关 → 1报关中 → 2放行(终态)；0/1→3报关受阻(必填原因)；3→0重报清原因
 * 用 Mockito mock Service，直接调 Controller.advance()（HttpServletRequest 未使用，传 null）
 */
@ExtendWith(MockitoExtension.class)
@DisplayName("白盒-G7 报关状态机")
class CustomsStateMachineTest {

    @Mock private CustomsDeclarationService declarationService;
    @InjectMocks private CustomsApiController controller;

    private CustomsDeclaration decl;

    @BeforeEach
    void setUp() {
        decl = new CustomsDeclaration();
        decl.setId(1L);
        decl.setDeclarationNo("DEC-TEST-001");
        decl.setCustomsStatus(0);
        // lenient: 校验失败类用例不会走到 update，公共 stub 不必强制被用到
        Mockito.lenient().when(declarationService.getById(1L)).thenReturn(decl);
        Mockito.lenient().when(declarationService.update(any())).thenReturn(1);
    }

    private Map<String, Object> body(Object status, Object reason) {
        Map<String, Object> m = new HashMap<>();
        m.put("customsStatus", status);
        if (reason != null) m.put("rejectReason", reason);
        return m;
    }

    private Result<?> advance(Object status, Object reason) {
        return controller.advance(1L, body(status, reason), null);
    }

    @Test
    @DisplayName("合法:0→1推进")
    void legal_0_to_1() {
        Result<?> r = advance(1, null);
        assertEquals(200, r.getCode());
        assertEquals(1, decl.getCustomsStatus());
    }

    @Test
    @DisplayName("合法:1→2放行终态")
    void legal_1_to_2() {
        decl.setCustomsStatus(1);
        Result<?> r = advance(2, null);
        assertEquals(200, r.getCode());
        assertEquals(2, decl.getCustomsStatus());
    }

    @Test
    @DisplayName("终态:2→任意拒绝")
    void terminal_2_rejects() {
        decl.setCustomsStatus(2);
        Result<?> r = advance(1, null);
        assertEquals(400, r.getCode());
        assertTrue(r.getMsg().contains("非法状态流转"));
        verify(declarationService, never()).update(any());
    }

    @Test
    @DisplayName("合法:0→3驳回带原因")
    void legal_0_to_3_withReason() {
        Result<?> r = advance(3, "查验不合格");
        assertEquals(200, r.getCode());
        assertEquals(3, decl.getCustomsStatus());
        assertEquals("查验不合格", decl.getRejectReason());
    }

    @Test
    @DisplayName("驳回必填原因-缺失拒绝")
    void reject_requiresReason() {
        Result<?> r = advance(3, null);
        assertEquals(400, r.getCode());
        assertTrue(r.getMsg().contains("驳回必须填写原因"));
        verify(declarationService, never()).update(any());
    }

    @Test
    @DisplayName("驳回必填原因-空白串拒绝")
    void reject_requiresReason_blank() {
        Result<?> r = advance(3, "   ");
        assertEquals(400, r.getCode());
        verify(declarationService, never()).update(any());
    }

    @Test
    @DisplayName("合法:3→0重报并清除原因")
    void legal_3_to_0_clearsReason() {
        decl.setCustomsStatus(3);
        decl.setRejectReason("上次驳回原因");
        Result<?> r = advance(0, null);
        assertEquals(200, r.getCode());
        assertEquals(0, decl.getCustomsStatus());
        assertEquals("", decl.getRejectReason(), "重报应清空驳回原因");
    }

    @Test
    @DisplayName("非法跳级:0→2拒绝")
    void illegal_skip_0_to_2() {
        Result<?> r = advance(2, null);
        assertEquals(400, r.getCode());
        verify(declarationService, never()).update(any());
    }

    @Test
    @DisplayName("非法回退:1→0拒绝")
    void illegal_back_1_to_0() {
        decl.setCustomsStatus(1);
        Result<?> r = advance(0, null);
        assertEquals(400, r.getCode());
    }

    @Test
    @DisplayName("缺目标状态参数拒绝")
    void missingTarget_rejected() {
        Result<?> r = advance(null, null);
        assertEquals(400, r.getCode());
        assertTrue(r.getMsg().contains("缺少目标状态"));
    }

    @Test
    @DisplayName("报关单不存在404")
    void missingDeclaration_404() {
        when(declarationService.getById(999L)).thenReturn(null);
        Result<?> r = controller.advance(999L, body(1, null), null);
        assertEquals(404, r.getCode());
    }

    @Test
    @DisplayName("更新失败500")
    void updateFailure_500() {
        when(declarationService.update(any())).thenReturn(0);
        Result<?> r = advance(1, null);
        assertEquals(500, r.getCode());
    }
}
