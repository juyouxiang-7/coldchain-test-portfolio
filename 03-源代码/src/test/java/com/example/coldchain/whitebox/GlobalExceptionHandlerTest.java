package com.example.coldchain.whitebox;

import com.example.coldchain.common.GlobalExceptionHandler;
import com.example.coldchain.common.Result;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataIntegrityViolationException;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 白盒单测 · BUG-161 配套：409 文案区分「唯一键冲突（可重试）」与「外键引用（先处理关联数据）」
 * 原实现两者共用一句「该记录被其他数据引用或违反数据约束」，并发撞号时用户看不懂、也不知道能重试
 */
@DisplayName("白盒-409 唯一键冲突可重试文案")
class GlobalExceptionHandlerTest {

    private final GlobalExceptionHandler handler = new GlobalExceptionHandler();

    @Test
    @DisplayName("Duplicate entry → 409 且提示稍后重试")
    void duplicateKeyShouldHintRetry() {
        DataIntegrityViolationException e = new DataIntegrityViolationException(
                "insert failed",
                new RuntimeException("Duplicate entry 'CD20261220163224098' for key 'customs_declaration.uq_declaration_no'"));
        Result<Void> r = handler.handleDataIntegrityViolation(e);
        assertEquals(409, r.getCode());
        assertTrue(r.getMsg().contains("稍后重试"), "唯一键冲突应提示可重试，实际：" + r.getMsg());
    }

    @Test
    @DisplayName("外键约束 → 409 保留原文案（先处理关联数据）")
    void foreignKeyShouldKeepOriginalMessage() {
        DataIntegrityViolationException e = new DataIntegrityViolationException(
                "delete failed",
                new RuntimeException("Cannot delete or update a parent row: a foreign key constraint fails"));
        Result<Void> r = handler.handleDataIntegrityViolation(e);
        assertEquals(409, r.getCode());
        assertTrue(r.getMsg().contains("被其他数据引用"), "外键应保留原文案，实际：" + r.getMsg());
    }
}
