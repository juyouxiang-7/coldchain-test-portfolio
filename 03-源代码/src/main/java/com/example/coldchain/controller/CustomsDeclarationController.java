package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.CustomsStatusRule;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.CustomsDeclaration;
import com.example.coldchain.service.CustomsDeclarationService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.util.ConvertUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/customs")

public class CustomsDeclarationController {
    @Autowired
    private CustomsDeclarationService customsDeclarationService;

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @GetMapping("/list")
    public Result<List<CustomsDeclaration>> list(@RequestParam(required = false) String keyword,
                                                 @RequestParam(required = false) String customsStatus,
                                                 @RequestParam(required = false) String port){
        if (keyword != null || customsStatus != null || port != null) {
            Map<String, Object> params = new HashMap<>();
            params.put("keyword", keyword);
            params.put("customsStatus", customsStatus);
            params.put("port", port);
            return Result.ok(customsDeclarationService.search(params));
        }
        return Result.ok(customsDeclarationService.listAll());
    }

    @GetMapping("/{id}")
    public Result<CustomsDeclaration> getById(@PathVariable Long id){
        return Result.ok(customsDeclarationService.getById(id));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody Map<String, Object> requestData) {
        CustomsDeclaration declaration = new CustomsDeclaration();

        // 自动生成报关单号
        String declarationNo = "CN-" + System.currentTimeMillis();
        declaration.setDeclarationNo(declarationNo);

        // BUG-98：报关单与订单是逻辑关联（无 DB 外键），原实现允许挂在不存在的订单号上
        String orderNo = (String) requestData.get("orderNo");
        if (orderNo == null || orderNo.trim().isEmpty()) {
            return Result.fail(400, "关联订单号（orderNo）不能为空");
        }
        if (purchaseOrderService.getByOrderNo(orderNo.trim()) == null) {
            return Result.fail(400, "关联订单不存在：" + orderNo);
        }
        declaration.setOrderNo(orderNo.trim());
        declaration.setCargoName((String) requestData.get("cargoName"));
        declaration.setOrigin((String) requestData.get("origin"));
        declaration.setPort((String) requestData.get("port"));
        declaration.setWeight(ConvertUtil.toBigDecimal(requestData.get("weight")));
        declaration.setValue(ConvertUtil.toBigDecimal(requestData.get("value")));
        declaration.setCustomsStatus(ConvertUtil.toInt(requestData.get("customsStatus")));
        declaration.setDeclareTime(ConvertUtil.toLocalDateTime(requestData.get("declareTime")));
        declaration.setRemark((String) requestData.get("remark"));

        // 状态枚举校验（BUG-38）：新申报只能从 0 待申报开始
        if (declaration.getCustomsStatus() == null) {
            declaration.setCustomsStatus(0);
        } else if (declaration.getCustomsStatus() != 0) {
            return Result.fail(400, "新增报关单状态只能为 0（待申报）");
        }

        return customsDeclarationService.add(declaration) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody Map<String, Object> requestData) {
        CustomsDeclaration declaration = new CustomsDeclaration();
        declaration.setId(ConvertUtil.toLong(requestData.get("id")));
        String updOrderNo = (String) requestData.get("orderNo");
        if (updOrderNo != null && !updOrderNo.trim().isEmpty()
                && purchaseOrderService.getByOrderNo(updOrderNo.trim()) == null) {
            return Result.fail(400, "关联订单不存在：" + updOrderNo);   // BUG-98：更新同样不允许挂不存在的订单
        }
        declaration.setOrderNo(updOrderNo != null && !updOrderNo.trim().isEmpty() ? updOrderNo.trim() : null);
        declaration.setCargoName((String) requestData.get("cargoName"));
        declaration.setOrigin((String) requestData.get("origin"));
        declaration.setPort((String) requestData.get("port"));
        declaration.setWeight(ConvertUtil.toBigDecimal(requestData.get("weight")));
        declaration.setValue(ConvertUtil.toBigDecimal(requestData.get("value")));
        declaration.setCustomsStatus(ConvertUtil.toInt(requestData.get("customsStatus")));
        declaration.setDeclareTime(ConvertUtil.toLocalDateTime(requestData.get("declareTime")));
        declaration.setRemark((String) requestData.get("remark"));

        // 报关状态机（BUG-38 初版，BUG-131 统一）：0 待报关 → 1 报关中 → 2 放行（终态）；
        // 0/1 → 3 报关受阻；3 → 0 重新申报。规则抽到 CustomsStatusRule，与移动端共用同一张表。
        // 原实现是「只允许原地或前进一步」的算术判断，导致后台无法标记报关受阻、也无法重新申报。
        if (declaration.getId() == null) {
            return Result.fail(400, "报关单 id 不能为空");
        }
        CustomsDeclaration current = customsDeclarationService.getById(declaration.getId());
        if (current == null) {
            return Result.fail(400, "报关单不存在：" + declaration.getId());
        }
        if (declaration.getCustomsStatus() == null) {
            declaration.setCustomsStatus(current.getCustomsStatus());
        } else {
            int from = current.getCustomsStatus() == null ? CustomsStatusRule.DRAFT : current.getCustomsStatus();
            int to = declaration.getCustomsStatus();
            if (to < CustomsStatusRule.DRAFT || to > CustomsStatusRule.REJECTED
                    || (to != from && !CustomsStatusRule.canTransit(from, to))) {
                return Result.fail(400, String.format(
                        "报关状态非法流转：不允许从「%s」变更为「%s」（当前状态允许：%s）",
                        CustomsStatusRule.text(from), CustomsStatusRule.text(to),
                        CustomsStatusRule.allowedText(from)));
            }
        }

        return customsDeclarationService.update(declaration) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    @RequirePermission("biz:write")

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id){
        return customsDeclarationService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
