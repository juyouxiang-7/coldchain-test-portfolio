package com.example.coldchain.whitebox;

import com.example.coldchain.util.HumidityStandard;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 白盒单测 · 湿度标准口径（遗留项批次⑥：湿度启用）
 * 服务端与前端 temperature.html getHumidityStandard 必须同口径——
 * 本测试锁定关键词映射，修改服务端时若不同步前端会在此失败。
 */
@DisplayName("白盒-货物类型湿度标准")
class HumidityStandardTest {

    @Test
    @DisplayName("关键词映射：叶菜/水产/根茎/肉 各走对应区间")
    void keywordMapping() {
        assertArrayEquals(new int[]{85, 95}, HumidityStandard.of("叶菜类菠菜"));
        assertArrayEquals(new int[]{85, 98}, HumidityStandard.of("冰鲜虾水产"));
        assertArrayEquals(new int[]{65, 85}, HumidityStandard.of("胡萝卜根茎"));
        assertArrayEquals(new int[]{70, 85}, HumidityStandard.of("猪肉"));
        assertArrayEquals(new int[]{75, 90}, HumidityStandard.of("纯牛奶"));
    }

    @Test
    @DisplayName("无匹配关键词回默认区间 75~95；null/空白同默认")
    void defaultFallback() {
        assertArrayEquals(new int[]{75, 95}, HumidityStandard.of("R8测试货"));
        assertArrayEquals(new int[]{75, 95}, HumidityStandard.of(null));
        assertArrayEquals(new int[]{75, 95}, HumidityStandard.of("  "));
    }

    @Test
    @DisplayName("值域校验：0/100 合法，负数/超 100/null 非法")
    void validRange() {
        assertTrue(HumidityStandard.inValidRange(0.0));
        assertTrue(HumidityStandard.inValidRange(100.0));
        assertFalse(HumidityStandard.inValidRange(-0.1));
        assertFalse(HumidityStandard.inValidRange(200.0));
        assertFalse(HumidityStandard.inValidRange(null));
    }

    @Test
    @DisplayName("越界判定：默认区间下 60/200 越界，80 在界内；null 恒不越界")
    void outOfRange() {
        assertTrue(HumidityStandard.isOutOfRange(60.0, "R8测试货"));
        assertTrue(HumidityStandard.isOutOfRange(200.0, "R8测试货"));
        assertFalse(HumidityStandard.isOutOfRange(80.0, "R8测试货"));
        assertFalse(HumidityStandard.isOutOfRange(null, "水果"));
    }

    @Test
    @DisplayName("同货物类型专有区间优先于默认：叶菜 84 在界（默认界外）")
    void typeSpecificRangeWins() {
        // 默认区间 75~95 下 84 不越界；叶菜 85~95 下 84 越界——验证类型区间生效
        assertTrue(HumidityStandard.isOutOfRange(84.0, "叶菜"));
        assertFalse(HumidityStandard.isOutOfRange(84.0, "其他货"));
    }
}
