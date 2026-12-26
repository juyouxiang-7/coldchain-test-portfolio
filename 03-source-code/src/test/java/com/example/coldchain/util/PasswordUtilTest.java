package com.example.coldchain.util;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * PasswordUtil 单元测试（静态工具类，直接可测）
 * 覆盖 encode/matches/encodeWithStrength/isValidPassword/getValidationMessage 全分支
 */
class PasswordUtilTest {

    // ---------- encode ----------

    @Test
    @DisplayName("encode: null 与空白串抛 IllegalArgumentException")
    void encode_nullOrBlank_throws() {
        assertThrows(IllegalArgumentException.class, () -> PasswordUtil.encode(null));
        assertThrows(IllegalArgumentException.class, () -> PasswordUtil.encode("   "));
    }

    @Test
    @DisplayName("encode/matches: 往返匹配且盐生效（两次编码结果不同）")
    void encode_matches_roundTripAndSalt() {
        String hash = PasswordUtil.encode("raw123");
        assertTrue(PasswordUtil.matches("raw123", hash));
        assertFalse(PasswordUtil.matches("wrong", hash));
        assertNotEquals(hash, PasswordUtil.encode("raw123"), "BCrypt 随机盐应使两次编码结果不同");
    }

    @Test
    @DisplayName("matches: 任一入参为 null 返回 false 而不是抛异常")
    void matches_nullSafe() {
        assertFalse(PasswordUtil.matches(null, "hash"));
        assertFalse(PasswordUtil.matches("raw", null));
    }

    // ---------- encodeWithStrength ----------

    @Test
    @DisplayName("encodeWithStrength: 边界 4 与 12 可用，3 与 32 抛异常（注：强度>20 因 2^n 指数计算成本不可实际执行，v1.1 修正设计缺陷）")
    void encodeWithStrength_boundary() {
        assertTrue(PasswordUtil.matches("raw123", PasswordUtil.encodeWithStrength("raw123", 4)));
        assertTrue(PasswordUtil.matches("raw123", PasswordUtil.encodeWithStrength("raw123", 12)));
        assertThrows(IllegalArgumentException.class,
                () -> PasswordUtil.encodeWithStrength("raw123", 3));
        assertThrows(IllegalArgumentException.class,
                () -> PasswordUtil.encodeWithStrength("raw123", 32));
    }

    // ---------- isValidPassword / getValidationMessage ----------

    @Test
    @DisplayName("isValidPassword: 8 位全类型通过，缺任一类型拒绝")
    void isValidPassword_matrix() {
        assertTrue(PasswordUtil.isValidPassword("Abcdef1@"));
        assertFalse(PasswordUtil.isValidPassword(null));
        assertFalse(PasswordUtil.isValidPassword("abcdef1@"), "缺大写");
        assertFalse(PasswordUtil.isValidPassword("ABCDEF1@"), "缺小写");
        assertFalse(PasswordUtil.isValidPassword("Abcdefg@"), "缺数字");
        assertFalse(PasswordUtil.isValidPassword("Abcdef12"), "缺特殊字符");
        assertFalse(PasswordUtil.isValidPassword("Ab1@"), "长度不足 8");
    }

    @Test
    @DisplayName("getValidationMessage: 逐分支返回对应文案")
    void getValidationMessage_branches() {
        assertEquals("密码不能为空", PasswordUtil.getValidationMessage(null));
        assertEquals("密码长度至少为8位", PasswordUtil.getValidationMessage("Ab1@x"));
        assertEquals("密码必须包含小写字母", PasswordUtil.getValidationMessage("ABCDEF1@"));
        assertEquals("密码必须包含大写字母", PasswordUtil.getValidationMessage("abcdef1@"));
        assertEquals("密码必须包含数字", PasswordUtil.getValidationMessage("Abcdefg@"));
        assertEquals("密码必须包含特殊字符(@$!%*?&)", PasswordUtil.getValidationMessage("Abcdef12"));
        assertEquals("密码格式正确", PasswordUtil.getValidationMessage("Abcdef1@"));
    }
}
