package com.example.coldchain.pojo;

import lombok.Data;
import java.time.LocalDateTime;

/**
 * C 端客户（独立于后台员工账号 sys_user）
 */
@Data
public class Customer {
    private Long id;
    private String username;
    private String password;
    private String nickname;
    private String phone;
    private String email;
    private Integer status;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
