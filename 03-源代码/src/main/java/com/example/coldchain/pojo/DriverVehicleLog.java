package com.example.coldchain.pojo;

import java.time.LocalDateTime;

/**
 * 司机-车辆绑定变更流水（遗留项批次③，R8 TC-AUDIT-002 归档项落实）
 */
public class DriverVehicleLog {
    private Long id;
    private Long driverId;
    private String vehiclePlate;
    /** BIND=绑定 / UNBIND=解绑 / CHANGE=换绑 */
    private String action;
    private String detail;
    private String operator;
    private LocalDateTime createTime;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getDriverId() { return driverId; }
    public void setDriverId(Long driverId) { this.driverId = driverId; }
    public String getVehiclePlate() { return vehiclePlate; }
    public void setVehiclePlate(String vehiclePlate) { this.vehiclePlate = vehiclePlate; }
    public String getAction() { return action; }
    public void setAction(String action) { this.action = action; }
    public String getDetail() { return detail; }
    public void setDetail(String detail) { this.detail = detail; }
    public String getOperator() { return operator; }
    public void setOperator(String operator) { this.operator = operator; }
    public LocalDateTime getCreateTime() { return createTime; }
    public void setCreateTime(LocalDateTime createTime) { this.createTime = createTime; }
}
