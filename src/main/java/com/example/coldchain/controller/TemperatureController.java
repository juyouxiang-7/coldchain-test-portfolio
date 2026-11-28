package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.service.TemperatureService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.List;

@RestController
@RequestMapping("/temperature")
public class TemperatureController {

    @Autowired
    private TemperatureService temperatureService;

    @GetMapping("/list")
    public Result<List<Temperature>> list(
            @RequestParam(required = false) String taskId,
            @RequestParam(required = false) Integer status,
            @RequestParam(required = false) String vehiclePlate) {
        // RQ-02：组合过滤改 AND 语义（原 if-else 串联导致 taskId+status 同传时 status 被忽略）
        List<Temperature> result = temperatureService.searchByConditions(taskId, status, vehiclePlate);
        return Result.ok(result != null ? result : new ArrayList<>());
    }

    @GetMapping("/{id}")
    public Result<Temperature> getById(@PathVariable Long id) {
        return Result.ok(temperatureService.getById(id));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody Temperature temperature) {
        // 如果有温度范围，自动判断状态
        judgeStatus(temperature);
        return temperatureService.add(temperature) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody Temperature temperature) {
        // 从数据库获取原始记录
        Temperature existing = temperatureService.getById(temperature.getId());
        if (existing == null) {
            return Result.fail(404, "记录不存在");
        }

        // BUG-101：局部更新必须只覆盖「显式传了值」的字段。
        // 原实现无条件 setCurrentTemp(body)，只改备注时会把温度写成 NULL，service 里再 compareTo 直接 NPE（被兜成 400 空文案）。
        if (temperature.getVehiclePlate() != null) {
            existing.setVehiclePlate(temperature.getVehiclePlate());
        }
        if (temperature.getLocation() != null) {
            existing.setLocation(temperature.getLocation());
        }
        if (temperature.getCurrentTemp() != null) {
            existing.setCurrentTemp(temperature.getCurrentTemp());
        }
        if (temperature.getCurrentHumidity() != null) {
            existing.setCurrentHumidity(temperature.getCurrentHumidity());
        }
        if (temperature.getRemark() != null) {
            existing.setRemark(temperature.getRemark());
        }
        if (temperature.getMinTemp() != null) {
            existing.setMinTemp(temperature.getMinTemp());
        }
        if (temperature.getMaxTemp() != null) {
            existing.setMaxTemp(temperature.getMaxTemp());
        }

        // 重新判断温度状态
        judgeStatus(existing);

        return temperatureService.update(existing) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    @RequirePermission("biz:write")

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        // BUG-100：删除不存在的记录返回 404，而不是 500「删除失败」
        int rows = temperatureService.delete(id);
        return rows > 0 ? Result.ok("删除成功", null) : Result.fail(404, "记录不存在：" + id);
    }

    /** 根据温度范围自动判定状态：范围内正常(1)，越界异常(0) */
    private void judgeStatus(Temperature t) {
        if (t.getMinTemp() != null && t.getMaxTemp() != null && t.getCurrentTemp() != null) {
            boolean inRange = t.getCurrentTemp().compareTo(t.getMinTemp()) >= 0
                    && t.getCurrentTemp().compareTo(t.getMaxTemp()) <= 0;
            t.setStatus(inRange ? StatusConstants.TEMP_NORMAL : StatusConstants.TEMP_ABNORMAL);
        }
    }
}
