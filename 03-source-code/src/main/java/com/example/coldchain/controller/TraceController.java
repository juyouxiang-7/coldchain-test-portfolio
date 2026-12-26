package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.service.TemperatureService;
import com.example.coldchain.service.TransportTaskService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.*;

@RestController
@RequestMapping("/trace")
public class TraceController {

    @Autowired
    private TransportTaskService transportTaskService;

    @Autowired
    private TemperatureService temperatureService;

    @GetMapping("/query")
    public Result<Map<String, Object>> queryTrace(
            @RequestParam String taskNo,
            @RequestParam(required = false) String nodeType) {

        if (taskNo == null || taskNo.trim().isEmpty()) {
            return Result.fail(400, "任务编号不能为空");
        }

        TransportTask task = transportTaskService.getByTaskNo(taskNo);
        if (task == null) {
            return Result.fail(400, "未找到该任务");
        }

        Map<String, Object> data = new HashMap<>();
        data.put("task", task);
        data.put("traces", buildTraces(taskNo, nodeType));
        return Result.ok("查询成功", data);
    }

    /**
     * BUG-88：导出报告必须与页面同源同构，否则「溯源报告」缺明细无法作为交付物。
     * 复用同一套聚合逻辑，避免两条路径口径漂移。
     */
    @GetMapping("/export")
    public Result<Map<String, Object>> exportTrace(@RequestParam String taskNo) {
        if (taskNo == null || taskNo.trim().isEmpty()) {
            return Result.fail(400, "任务编号不能为空");
        }
        TransportTask task = transportTaskService.getByTaskNo(taskNo);
        if (task == null) {
            return Result.fail(400, "未找到该任务");
        }
        List<Map<String, Object>> traces = buildTraces(taskNo, null);
        Map<String, Object> data = new HashMap<>();
        data.put("task", task);
        data.put("traces", traces);
        data.put("traceCount", traces.size());
        data.put("exportTime", java.time.LocalDateTime.now().toString());
        return Result.ok("导出成功", data);
    }

    /**
     * 轨迹节点聚合：从 temperature 表按任务取证，时间正序。
     *
     * @param nodeType 为空表示不筛选
     */
    private List<Map<String, Object>> buildTraces(String taskNo, String nodeType) {
        List<Temperature> temps = temperatureService.searchByTaskId(taskNo);
        List<Map<String, Object>> traceList = new ArrayList<>();
        if (temps == null || temps.isEmpty()) {
            return traceList;
        }
        for (Temperature t : temps) {
            Map<String, Object> node = new HashMap<>();
            node.put("title", t.getLocation());
            node.put("time", t.getRecordTime() != null ? t.getRecordTime().toString() : "");
            node.put("desc", t.getRemark() != null ? t.getRemark() : "温度记录");
            node.put("location", t.getLocation());
            node.put("vehicleNo", t.getVehiclePlate());
            node.put("temperature", t.getCurrentTemp() + "°C");
            node.put("status", t.getStatus() != null && t.getStatus() == StatusConstants.TEMP_NORMAL ? "success" : "danger");

            // 根据 location 判断节点类型
            String loc = t.getLocation() != null ? t.getLocation() : "";
            if (loc.contains("口岸") || loc.contains("友谊关")) {
                node.put("type", StatusConstants.NODE_CUSTOMS);
            } else if (loc.contains("销地仓") || loc.contains("广州")) {
                node.put("type", StatusConstants.NODE_DELIVERY);
            } else if (loc.contains("冷链中心") || loc.contains("集货点")) {
                node.put("type", StatusConstants.NODE_WAREHOUSE);
            } else {
                node.put("type", StatusConstants.NODE_TRANSPORT);
            }

            if (nodeType == null || nodeType.isEmpty() || nodeType.equals(node.get("type"))) {
                traceList.add(node);
            }
        }
        return traceList;
    }
}
