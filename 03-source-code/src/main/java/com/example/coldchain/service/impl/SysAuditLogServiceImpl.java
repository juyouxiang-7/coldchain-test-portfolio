package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.SysAuditLogMapper;
import com.example.coldchain.pojo.SysAuditLog;
import com.example.coldchain.service.SysAuditLogService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;

@Service
public class SysAuditLogServiceImpl implements SysAuditLogService {

    @Autowired
    private SysAuditLogMapper sysAuditLogMapper;

    /** 审计落库失败不影响业务主流程（吞异常记日志） */
    @Override
    public void record(SysAuditLog log) {
        try {
            sysAuditLogMapper.insert(log);
        } catch (Exception e) {
            org.slf4j.LoggerFactory.getLogger(getClass()).error("审计日志落库失败", e);
        }
    }

    @Override
    public List<SysAuditLog> list(String operator, String endpoint, String startTime, String endTime) {
        return sysAuditLogMapper.list(operator, endpoint, startTime, endTime);
    }

    /** RQ-07：审计真分页（先筛后分页），page 与 count 共用同一 where（BUG-106 教训：分页契约防错位） */
    @Override
    public Map<String, Object> page(String operator, String endpoint, String startTime, String endTime,
                                    Integer pageNum, Integer pageSize) {
        int pn = (pageNum == null || pageNum < 1) ? 1 : pageNum;
        int ps = (pageSize == null || pageSize < 1) ? 20 : Math.min(pageSize, 200);
        Map<String, Object> data = new java.util.HashMap<>();
        data.put("total", sysAuditLogMapper.count(operator, endpoint, startTime, endTime));
        data.put("page", pn);
        data.put("size", ps);
        int from = (pn - 1) * ps;
        List<SysAuditLog> rows = sysAuditLogMapper.page(operator, endpoint, startTime, endTime, from, ps);
        data.put("list", rows);
        int total = (int) data.get("total");
        data.put("pages", (total + ps - 1) / ps);
        return data;
    }
}
