package com.example.coldchain.pojo;

import com.fasterxml.jackson.annotation.JsonIgnore;
import lombok.Data;
import java.time.LocalDateTime;

@Data
public class Supplier {
    private Long id;
    private Integer deleted; // F-08 软删除标志：0-在用 1-已删除
    private String supplierName;
    private String contactPerson;
    private String phone;
    private String address;
    private String businessScope;
    private Integer status;
    private String username;          // H5 登录用户名（V5）
    @JsonIgnore
    private String password;          // H5 登录密码(BCrypt)，JSON 序列化脱敏
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}