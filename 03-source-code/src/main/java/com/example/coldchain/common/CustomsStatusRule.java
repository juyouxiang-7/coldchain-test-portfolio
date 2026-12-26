package com.example.coldchain.common;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 报关状态机：唯一事实来源（BUG-131）
 *
 * <p>状态语义与前端 BUG-120 修正后口径一致：0 待报关 / 1 报关中 / 2 放行（终态）/ 3 报关受阻。
 *
 * <p>此前管理页（PUT /customs/update）与移动端（POST /m/customs/declaration/{id}/status）
 * 各写一套规则：管理页用「只允许原地或前进一步」的算术判断，导致后台既无法标记「报关受阻」（0→3 被拒），
 * 也无法「重新申报」（3→0 被拒）；移动端却能做。两处抽到本类后统一。
 */
public final class CustomsStatusRule {

    /** 待报关 */
    public static final int DRAFT = 0;
    /** 报关中 */
    public static final int DECLARING = 1;
    /** 放行（终态） */
    public static final int RELEASED = 2;
    /** 报关受阻（可重新发起） */
    public static final int REJECTED = 3;

    private static final String[] TEXT = {"待报关", "报关中", "放行", "报关受阻"};

    /** from → 允许的 to 集合 */
    private static final Map<Integer, List<Integer>> LEGAL = new HashMap<>();

    static {
        LEGAL.put(DRAFT, Arrays.asList(DECLARING, REJECTED));
        LEGAL.put(DECLARING, Arrays.asList(RELEASED, REJECTED));
        LEGAL.put(RELEASED, Collections.emptyList());
        LEGAL.put(REJECTED, Arrays.asList(DRAFT));
    }

    private CustomsStatusRule() {
    }

    /** 当前状态允许流转到的目标集合（终态为空集合） */
    public static List<Integer> allowed(int from) {
        return LEGAL.getOrDefault(from, Collections.emptyList());
    }

    public static boolean canTransit(int from, int to) {
        return allowed(from).contains(to);
    }

    public static String text(int status) {
        return status >= 0 && status < TEXT.length ? TEXT[status] : String.valueOf(status);
    }

    /** 用于错误提示：「报关中、报关受阻」或「无（终态）」 */
    public static String allowedText(int from) {
        List<Integer> list = allowed(from);
        if (list.isEmpty()) {
            return "无（终态）";
        }
        StringBuilder sb = new StringBuilder();
        for (Integer s : list) {
            if (sb.length() > 0) {
                sb.append("、");
            }
            sb.append(text(s));
        }
        return sb.toString();
    }
}
