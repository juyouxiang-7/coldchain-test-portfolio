package com.example.coldchain.pojo;

import lombok.Data;
import java.time.LocalDateTime;

@Data
public class LogisticsNode {
    private Long id;
    private String nodeCode;
    private String nodeName;
    private String nodeType;
    private String location;
    private String contactPerson;    // 数据库有，实体缺失
    private String contactPhone;     // 数据库有，实体缺失
    private Integer sortOrder;
    private String remark;           // 数据库有，实体缺失（之前叫description）
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}