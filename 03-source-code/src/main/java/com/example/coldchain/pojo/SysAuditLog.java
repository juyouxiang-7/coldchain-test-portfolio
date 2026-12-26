package com.example.coldchain.pojo;

import lombok.Data;

import java.time.LocalDateTime;

/**
 * F-06 操作审计日志
 */
@Data
public class SysAuditLog {
    private Long id;
    private String operator;
    private String endpoint;
    private String httpMethod;
    private String paramsDigest;
    private Integer resultCode;
    private LocalDateTime createTime;
}
