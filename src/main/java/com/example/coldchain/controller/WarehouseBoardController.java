package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.service.GapAlertService;
import com.example.coldchain.service.TransportTaskService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 仓库只读看板（免登录，无敏感数据）
 * 内容：待出发/运输中任务的到仓视角概览 + G6 断档标记
 */
@RestController
@RequestMapping("/m/warehouse")
public class WarehouseBoardController {

    @Autowired
    private TransportTaskService taskService;

    @Autowired
    private GapAlertService gapAlertService;

    @GetMapping("/board")
    public Result<Map<String, Object>> board() {
        List<TransportTask> all = taskService.listAll();
        List<Map<String, Object>> departing = new ArrayList<>();
        List<Map<String, Object>> inTransit = new ArrayList<>();
        for (TransportTask t : all) {
            Map<String, Object> item = new HashMap<>();
            item.put("taskNo", t.getTaskNo());
            item.put("cargoType", t.getCargoType());
            item.put("routeName", t.getRouteName());
            item.put("endPoint", t.getEndPoint());
            item.put("vehiclePlateNo", t.getVehiclePlateNo());
            item.put("requireTemp", t.getRequireTemp());
            item.put("planEndTime", t.getPlanEndTime());
            item.put("driverName", t.getDriverName());
            if (t.getTaskStatus() != null && t.getTaskStatus() == 0) {
                departing.add(item);
            } else if (t.getTaskStatus() != null && t.getTaskStatus() == 1) {
                // G6：实时计算断档标记（恢复上报后自动消除）
                item.put("gapAlert", gapAlertService.isGap(t.getId(), t.getTaskNo(), t.getActualStartTime()));
                inTransit.add(item);
            }
        }
        Map<String, Object> data = new HashMap<>();
        data.put("departing", departing);
        data.put("inTransit", inTransit);
        return Result.ok(data);
    }
}
