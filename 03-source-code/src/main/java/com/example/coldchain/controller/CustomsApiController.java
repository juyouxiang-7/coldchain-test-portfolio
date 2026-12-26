package com.example.coldchain.controller;

import com.example.coldchain.common.CustomsStatusRule;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.CustomsDeclaration;
import com.example.coldchain.service.CustomsDeclarationService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import javax.servlet.http.HttpServletRequest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 通关专员 H5 接口（/m/customs/**，RoleInterceptor 校验 loginStaff = sys_user 内部员工）
 * G7 报关状态机：
 *   推进：0 待报关 → 1 报关中 → 2 放行（终态）
 *   驳回：0/1 → 3 报关受阻（必填原因）
 *   重报：3 → 0 待报关（重新发起）
 * 跳级与非法回退一律拒绝
 */
@RestController
@RequestMapping("/m/customs")
public class CustomsApiController {

    public static final int STATUS_REJECTED = CustomsStatusRule.REJECTED;

    /** 报关状态含义（与 customs_status 字段对应） */
    private static final String[] STATUS_TEXT = {"待报关", "报关中", "放行", "报关受阻"};

    // BUG-131：合法流转表统一由 CustomsStatusRule 维护，移动端与管理页共用同一份，
    // 避免两处各写一套导致「管理页不能驳回、移动端能」的分叉。

    @Autowired
    private CustomsDeclarationService customsDeclarationService;

    /** 报关单列表（可按状态筛选） */
    @GetMapping("/declarations")
    public Result<List<Map<String, Object>>> declarations(@RequestParam(required = false) Integer customsStatus) {
        List<CustomsDeclaration> all = customsDeclarationService.listAll();
        List<Map<String, Object>> data = new ArrayList<>();
        for (CustomsDeclaration d : all) {
            if (customsStatus != null && !customsStatus.equals(d.getCustomsStatus())) {
                continue;
            }
            data.add(view(d));
        }
        return Result.ok(data);
    }

    /**
     * 状态流转（G7 状态机）：
     * 推进 +1、驳回（0/1→3，必填原因）、重新发起（3→0）
     */
    @PostMapping("/declaration/{id}/status")
    public Result<Map<String, Object>> advance(@PathVariable Long id,
                                               @RequestBody Map<String, Object> body,
                                               HttpServletRequest request) {
        Integer target = body.get("customsStatus") instanceof Number
                ? ((Number) body.get("customsStatus")).intValue() : null;
        if (target == null) {
            return Result.fail(400, "缺少目标状态");
        }

        CustomsDeclaration d = customsDeclarationService.getById(id);
        if (d == null) {
            return Result.fail(404, "报关单不存在");
        }
        Integer current = d.getCustomsStatus() != null ? d.getCustomsStatus() : CustomsStatusRule.DRAFT;

        List<Integer> allowed = CustomsStatusRule.allowed(current);
        if (!allowed.contains(target)) {
            return Result.fail(400, String.format("非法状态流转：%s → %s（当前状态允许：%s）",
                    statusText(current), statusText(target),
                    allowed.isEmpty() ? "无（终态）" : joinText(allowed)));
        }

        // G7：驳回必填原因
        String rejectReason = body.get("rejectReason") instanceof String
                ? ((String) body.get("rejectReason")).trim() : null;
        if (target == STATUS_REJECTED && (rejectReason == null || rejectReason.isEmpty())) {
            return Result.fail(400, "驳回必须填写原因");
        }

        d.setCustomsStatus(target);
        if (target == STATUS_REJECTED) {
            d.setRejectReason(rejectReason);
        } else if (current == STATUS_REJECTED) {
            // 重新发起：清除上一轮驳回原因
            d.setRejectReason("");
        }
        if (customsDeclarationService.update(d) <= 0) {
            return Result.fail(500, "状态更新失败");
        }

        Map<String, Object> data = new HashMap<>();
        data.put("id", d.getId());
        data.put("declarationNo", d.getDeclarationNo());
        data.put("customsStatus", d.getCustomsStatus());
        data.put("customsStatusText", statusText(d.getCustomsStatus()));
        data.put("rejectReason", d.getRejectReason());
        return Result.ok(target == STATUS_REJECTED ? "已驳回，货物报关受阻"
                : (current == STATUS_REJECTED ? "已重新发起报关" : "已推进为：" + statusText(target)), data);
    }

    private String joinText(List<Integer> list) {
        StringBuilder sb = new StringBuilder();
        for (Integer s : list) {
            if (sb.length() > 0) sb.append("、");
            sb.append(statusText(s));
        }
        return sb.toString();
    }

    private Map<String, Object> view(CustomsDeclaration d) {
        Map<String, Object> item = new HashMap<>();
        item.put("id", d.getId());
        item.put("declarationNo", d.getDeclarationNo());
        item.put("orderNo", d.getOrderNo());
        item.put("cargoName", d.getCargoName());
        item.put("origin", d.getOrigin());
        item.put("value", d.getValue());
        item.put("port", d.getPort());
        item.put("customsStatus", d.getCustomsStatus() != null ? d.getCustomsStatus() : 0);
        item.put("customsStatusText", statusText(d.getCustomsStatus() != null ? d.getCustomsStatus() : 0));
        item.put("rejectReason", d.getRejectReason());
        item.put("declareTime", d.getDeclareTime());
        item.put("remark", d.getRemark());
        return item;
    }

    private String statusText(Integer s) {
        if (s == null || s < 0 || s >= STATUS_TEXT.length) return "未知";
        return STATUS_TEXT[s];
    }
}
