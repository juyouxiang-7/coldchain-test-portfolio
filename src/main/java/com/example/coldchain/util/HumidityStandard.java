package com.example.coldchain.util;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 货物类型湿度标准（遗留项批次⑥：湿度启用，服务端与前端 temperature.html
 * getHumidityStandard 同口径下沉）。
 *
 * 冷链湿度是防失水/霉变的关键指标：前端已按货物类型判定湿度越界并给出补救建议，
 * 但服务端此前只存不判（API 直调 200% 湿度照样入库），前后端口径割裂。
 * 本类作为服务端唯一判定口径，修改时必须同步前端 temperature.html。
 */
public final class HumidityStandard {

    /** 货物类型湿度区间 [min, max]（百分比），与前端 getHumidityStandard 同口径 */
    private static final Map<String, int[]> BY_KEYWORD = new LinkedHashMap<>();
    /** 未匹配任何关键词时的默认区间（与前端一致） */
    public static final int DEFAULT_MIN = 75;
    public static final int DEFAULT_MAX = 95;

    static {
        // 乳品关键词必须先于肉类（"牛奶/牛乳"含"牛"字，肉类区间 70~85 会误吞乳品）——
        // 单测 HumidityStandardTest.keywordMapping 锁定此优先级
        BY_KEYWORD.put("酸奶", new int[]{75, 90});
        BY_KEYWORD.put("奶", new int[]{75, 90});
        BY_KEYWORD.put("乳", new int[]{75, 90});
        BY_KEYWORD.put("叶菜", new int[]{85, 95});
        BY_KEYWORD.put("菠菜", new int[]{85, 95});
        BY_KEYWORD.put("生菜", new int[]{85, 95});
        BY_KEYWORD.put("青菜", new int[]{85, 95});
        BY_KEYWORD.put("白菜", new int[]{85, 95});
        BY_KEYWORD.put("果实", new int[]{80, 95});
        BY_KEYWORD.put("番茄", new int[]{80, 95});
        BY_KEYWORD.put("黄瓜", new int[]{80, 95});
        BY_KEYWORD.put("青椒", new int[]{80, 95});
        BY_KEYWORD.put("茄子", new int[]{80, 95});
        BY_KEYWORD.put("根茎", new int[]{65, 85});
        BY_KEYWORD.put("胡萝卜", new int[]{65, 85});
        BY_KEYWORD.put("土豆", new int[]{65, 85});
        BY_KEYWORD.put("萝卜", new int[]{65, 85});
        BY_KEYWORD.put("菌", new int[]{85, 98});
        BY_KEYWORD.put("菇", new int[]{85, 98});
        BY_KEYWORD.put("蘑菇", new int[]{85, 98});
        BY_KEYWORD.put("水果", new int[]{80, 95});
        BY_KEYWORD.put("草莓", new int[]{80, 95});
        BY_KEYWORD.put("葡萄", new int[]{80, 95});
        BY_KEYWORD.put("樱桃", new int[]{80, 95});
        BY_KEYWORD.put("蓝莓", new int[]{80, 95});
        BY_KEYWORD.put("肉", new int[]{70, 85});
        BY_KEYWORD.put("禽", new int[]{70, 85});
        BY_KEYWORD.put("鸡", new int[]{70, 85});
        BY_KEYWORD.put("猪", new int[]{70, 85});
        BY_KEYWORD.put("牛", new int[]{70, 85});
        BY_KEYWORD.put("水产", new int[]{85, 98});
        BY_KEYWORD.put("鱼", new int[]{85, 98});
        BY_KEYWORD.put("虾", new int[]{85, 98});
        BY_KEYWORD.put("蟹", new int[]{85, 98});
        BY_KEYWORD.put("海鲜", new int[]{85, 98});
    }

    private HumidityStandard() {
    }

    /** 按货物类型（任务 cargo_type）解析湿度标准区间，无匹配回默认值 */
    public static int[] of(String cargoType) {
        if (cargoType != null && !cargoType.trim().isEmpty()) {
            String lower = cargoType.toLowerCase();
            for (Map.Entry<String, int[]> e : BY_KEYWORD.entrySet()) {
                if (lower.contains(e.getKey())) {
                    return e.getValue();
                }
            }
        }
        return new int[]{DEFAULT_MIN, DEFAULT_MAX};
    }

    /** 湿度值域合法（物理口径 0~100%，null 由调用方决定是否放行） */
    public static boolean inValidRange(Double humidity) {
        return humidity != null && humidity >= 0 && humidity <= 100;
    }

    /** 湿度是否越出货物标准区间 */
    public static boolean isOutOfRange(Double humidity, String cargoType) {
        if (humidity == null) {
            return false;
        }
        int[] std = of(cargoType);
        return humidity < std[0] || humidity > std[1];
    }
}
