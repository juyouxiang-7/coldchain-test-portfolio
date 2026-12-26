package com.example.coldchain.pojo;

import lombok.Data;
import java.time.LocalDateTime;

@Data
public class SysPermission {
    private Long id;
    private String permissionName;
    private String permissionCode;
    private Long parentId;
    private Integer type;
    private String url;
    private Integer sortOrder;
    private String icon;
    private Integer status;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
