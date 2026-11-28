package com.example.coldchain.util;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.math.BigDecimal;
import java.time.LocalDateTime;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

/**
 * ConvertUtil 单元测试（纯 POJO，不启 Spring 上下文）
 * 覆盖四个转换方法的全部分支：null / Number / 合法字符串 / 非法字符串
 */
class ConvertUtilTest {

    // ---------- toBigDecimal ----------

    @Test
    @DisplayName("toBigDecimal: null 返回 null")
    void toBigDecimal_null_returnsNull() {
        assertNull(ConvertUtil.toBigDecimal(null));
    }

    @Test
    @DisplayName("toBigDecimal: Number 与字符串两条路径")
    void toBigDecimal_numberAndString() {
        // 用 compareTo 断言，避免 scale 差异导致 equals 失败
        assertEquals(0, new BigDecimal("123").compareTo(ConvertUtil.toBigDecimal(123)));
        assertEquals(0, new BigDecimal("12.34").compareTo(ConvertUtil.toBigDecimal("12.34")));
    }

    @Test
    @DisplayName("toBigDecimal: 非法字符串抛 NumberFormatException")
    void toBigDecimal_invalidString_throws() {
        assertThrows(NumberFormatException.class, () -> ConvertUtil.toBigDecimal("abc"));
    }

    // ---------- toLong ----------

    @Test
    @DisplayName("toLong: null/Number/字符串/非法串 四分支")
    void toLong_branches() {
        assertNull(ConvertUtil.toLong(null));
        assertEquals(42L, ConvertUtil.toLong(42));
        assertEquals(42L, ConvertUtil.toLong("42"));
        assertThrows(NumberFormatException.class, () -> ConvertUtil.toLong("not-a-number"));
    }

    // ---------- toInt ----------

    @Test
    @DisplayName("toInt: null/Number/字符串/非法串 四分支")
    void toInt_branches() {
        assertNull(ConvertUtil.toInt(null));
        assertEquals(Integer.valueOf(7), ConvertUtil.toInt(7));
        assertEquals(Integer.valueOf(7), ConvertUtil.toInt("7"));
        assertThrows(NumberFormatException.class, () -> ConvertUtil.toInt("abc"));
    }

    // ---------- toLocalDateTime ----------

    @Test
    @DisplayName("toLocalDateTime: null/空串/空白 返回 null")
    void toLocalDateTime_nullEmptyBlank_returnsNull() {
        assertNull(ConvertUtil.toLocalDateTime(null));
        assertNull(ConvertUtil.toLocalDateTime(""));
        assertNull(ConvertUtil.toLocalDateTime("   "));
    }

    @Test
    @DisplayName("toLocalDateTime: ISO 格式解析成功")
    void toLocalDateTime_validString() {
        LocalDateTime expected = LocalDateTime.of(2024, 1, 1, 10, 0, 0);
        assertEquals(expected, ConvertUtil.toLocalDateTime("2024-01-01T10:00:00"));
    }

    @Test
    @DisplayName("toLocalDateTime: 非法格式抛 DateTimeParseException")
    void toLocalDateTime_invalidString_throws() {
        assertThrows(java.time.format.DateTimeParseException.class,
                () -> ConvertUtil.toLocalDateTime("2024/01/01 10:00:00"));
    }
}
