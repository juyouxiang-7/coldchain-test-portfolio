package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.mapper.DriverVehicleLogMapper;
import com.example.coldchain.pojo.DriverVehicleLog;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.List;

/**
 * 绑定变更流水查询（遗留项批次③，R8 TC-AUDIT-002 归档项落实）。
 * 只读接口：流水由 DataSyncService 在绑定变更点自动写入。
 */
@RestController
@RequestMapping("/bindingLog")
public class BindingLogController {

    @Autowired
    private DriverVehicleLogMapper driverVehicleLogMapper;

    /** 按 driverId / 车牌任意组合检索变更历史（AND 语义），时间倒序 */
    @GetMapping("/list")
    public Result<List<DriverVehicleLog>> list(
            @RequestParam(required = false) Long driverId,
            @RequestParam(required = false) String vehiclePlate) {
        List<DriverVehicleLog> list =
                driverVehicleLogMapper.searchByConditions(driverId, vehiclePlate);
        return Result.ok(list != null ? list : new ArrayList<>());
    }
}
