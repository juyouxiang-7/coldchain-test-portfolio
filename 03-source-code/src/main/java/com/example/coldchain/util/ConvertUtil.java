package com.example.coldchain.util;

import java.math.BigDecimal;
import java.time.LocalDateTime;

/**
 * 通用类型转换工具
 * 消除各 Controller 中重复的 Map 参数 → 实体字段转换代码
 */
public final class ConvertUtil {

    private ConvertUtil() {
    }

    /** 安全转换：Number 或字符串 → BigDecimal；null 返回 null */
    public static BigDecimal toBigDecimal(Object value) {
        if (value == null) {
            return null;
        }
        return value instanceof Number
                ? BigDecimal.valueOf(((Number) value).doubleValue())
                : new BigDecimal(value.toString());
    }

    /** 安全转换：任意对象 → Long；null 返回 null */
    public static Long toLong(Object value) {
        if (value == null) {
            return null;
        }
        return value instanceof Number
                ? ((Number) value).longValue()
                : Long.parseLong(value.toString());
    }

    /** 安全转换：任意对象 → Integer；null 返回 null */
    public static Integer toInt(Object value) {
        if (value == null) {
            return null;
        }
        return value instanceof Number
                ? ((Number) value).intValue()
                : Integer.parseInt(value.toString());
    }

    /** 安全转换：任意对象 → LocalDateTime；null/空串 返回 null */
    public static LocalDateTime toLocalDateTime(Object value) {
        if (value == null || value.toString().trim().isEmpty()) {
            return null;
        }
        return LocalDateTime.parse(value.toString());
    }
}
