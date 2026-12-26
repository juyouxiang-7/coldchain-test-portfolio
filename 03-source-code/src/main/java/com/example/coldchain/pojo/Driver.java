package com.example.coldchain.pojo;

import com.fasterxml.jackson.annotation.JsonIgnore;
import lombok.Data;
import java.time.LocalDateTime;

@Data
public class Driver {
    private Long id;
    private String driverName;
    private String phone;
    private String licenseNo;
    private String licenseType;      // 新增：驾照类型 A1/A2/B1/B2/C1
    private Integer age;              // 新增：年龄
    private Integer drivingYears;
    private String status;            // 修改：改为 String 类型 'active','rest','leave','off'
    private String nationality;       // 国籍：中国/泰国/老挝/缅甸/越南（入境段筛选 chineseDrivers 依赖此字段）
    private String username;          // H5 登录用户名（V5）
    @JsonIgnore
    private String password;          // H5 登录密码(BCrypt)，JSON 序列化脱敏
    private Integer accountStatus;    // H5 账号状态：0-未开通，1-正常，2-禁用
    private String vehiclePlate;      // 新增：当前车辆车牌号
    private Integer monthlyTasks;     // 新增：本月任务数
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}