package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.SysAuditLog;
import com.example.coldchain.service.SysAuditLogService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

/**
 * F-06 操作审计日志查询（仅 ADMIN，G5：system:manage）
 */
@RestController
@RequestMapping("/audit")
public class SysAuditLogController {

    @Autowired
    private SysAuditLogService auditLogService;

    /** 时间范围参数校验（yyyy-MM-dd，含头含尾），非法显式 400——list 与 page 共用 */
    private String validateDate(String startTime, String endTime) {
        if (startTime != null && !startTime.isEmpty() && !startTime.matches("\\d{4}-\\d{2}-\\d{2}")) {
            return "开始日期格式应为 yyyy-MM-dd";
        }
        if (endTime != null && !endTime.isEmpty() && !endTime.matches("\\d{4}-\\d{2}-\\d{2}")) {
            return "结束日期格式应为 yyyy-MM-dd";
        }
        return null;
    }

    /** 全量端点：保留兼容（RQ-06① 既有用例），新前端走 /audit/page */
    @RequirePermission("system:manage")
    @GetMapping("/list")
    public Result<List<SysAuditLog>> list(@RequestParam(required = false) String operator,
                                          @RequestParam(required = false) String endpoint,
                                          @RequestParam(required = false) String startTime,
                                          @RequestParam(required = false) String endTime) {
        String err = validateDate(startTime, endTime);
        if (err != null) {
            return Result.fail(400, err);
        }
        return Result.ok(auditLogService.list(operator, endpoint, startTime, endTime));
    }

    /** RQ-07：审计真分页（先筛后分页），契约 {total,page,size,pages,list} 与 /purchase/page 一致 */
    @RequirePermission("system:manage")
    @GetMapping("/page")
    public Result<Map<String, Object>> page(@RequestParam(required = false) String operator,
                                            @RequestParam(required = false) String endpoint,
                                            @RequestParam(required = false) String startTime,
                                            @RequestParam(required = false) String endTime,
                                            @RequestParam(required = false, defaultValue = "1") Integer pageNum,
                                            @RequestParam(required = false, defaultValue = "20") Integer pageSize) {
        String err = validateDate(startTime, endTime);
        if (err != null) {
            return Result.fail(400, err);
        }
        return Result.ok(auditLogService.page(operator, endpoint, startTime, endTime, pageNum, pageSize));
    }
}
