package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.TransportMonitor;
import com.example.coldchain.service.TransportMonitorService;
import com.example.coldchain.service.TransportTaskService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.time.LocalDateTime;
import java.util.List;

@RestController
@RequestMapping("/monitor")
public class TransportMonitorController {
    @Autowired
    private TransportMonitorService monitorService;

    @Autowired
    private TransportTaskService taskService;

    @GetMapping("/list")
    public Result<List<TransportMonitor>> list(){
        return Result.ok(monitorService.listAll());
    }

    @GetMapping("/task/{taskId}")
    public Result<List<TransportMonitor>> listByTask(@PathVariable Long taskId){
        return Result.ok(monitorService.listByTaskId(taskId));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody TransportMonitor monitor){
        // 参数校验（BUG-39）+ recordTime 默认值（BUG-33）
        if (monitor.getTaskId() == null) {
            return Result.fail(400, "关联任务（taskId）不能为空");
        }
        if (taskService.getById(monitor.getTaskId()) == null) {
            return Result.fail(400, "关联任务不存在：" + monitor.getTaskId());
        }
        if (monitor.getRecordTime() == null) {
            monitor.setRecordTime(LocalDateTime.now());
        }
        return monitorService.add(monitor) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }
}
