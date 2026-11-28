package com.example.coldchain.pojo;

import com.fasterxml.jackson.annotation.JsonIgnore;
import lombok.Data;
import java.time.LocalDateTime;

@Data
public class SysUser {
    private Long id;
    private String username;
    /** BCrypt 哈希，禁止下发到前端 */
    @JsonIgnore
    private String password;
    private String realName;
    private String phone;
    private String email;
    private Long roleId;
    private Integer status;
    /** 口令盐，禁止下发到前端 */
    @JsonIgnore
    private String salt;
    private LocalDateTime lastLoginTime;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}