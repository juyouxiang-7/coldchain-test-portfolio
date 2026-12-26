package com.example.coldchain.service;

import com.example.coldchain.pojo.SysAuditLog;
import java.util.List;
import java.util.Map;

public interface SysAuditLogService {
    void record(SysAuditLog log);

    List<SysAuditLog> list(String operator, String endpoint, String startTime, String endTime);

    /** RQ-07：审计真分页，返回 {total, page, size, pages, list}（契约与 /purchase/page 一致） */
    Map<String, Object> page(String operator, String endpoint, String startTime, String endTime,
                             Integer pageNum, Integer pageSize);
}
