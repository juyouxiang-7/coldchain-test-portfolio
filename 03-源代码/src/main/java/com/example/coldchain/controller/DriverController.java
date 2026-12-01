package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.Driver;
import com.example.coldchain.service.DriverService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/driver")

public class DriverController {

    @Autowired
    private DriverService driverService;

    @GetMapping("/list")
    public Result<List<Driver>> list(@RequestParam(required = false) String keyword,
                                     @RequestParam(required = false) String status,
                                     @RequestParam(required = false) String licenseType) {
        // 如果有查询参数，进行条件查询；否则返回全部
        if ((keyword != null && !keyword.trim().isEmpty()) ||
                (status != null && !status.trim().isEmpty()) ||
                (licenseType != null && !licenseType.trim().isEmpty())) {
            Map<String, Object> pageResult = driverService.listByPage(
                    keyword, status, licenseType, 1, 1000); // 使用足够大的 pageSize
            return Result.ok((List<Driver>) pageResult.get("list"));
        }
        return Result.ok(driverService.listAll());
    }

    @GetMapping("/{id}")
    public Result<Driver> getById(@PathVariable Long id) {
        Driver driver = driverService.getById(id);
        if (driver != null) {
            return Result.ok(driver);
        }
        return Result.fail(404, "司机不存在");
    }

    /** 驾驶证号占用查询（DRV-015：前端实时校验用，excludeId 供编辑场景排除自身） */
    @GetMapping("/checkLicenseNoExists")
    public Result<Boolean> checkLicenseNoExists(@RequestParam String licenseNo,
                                                @RequestParam(required = false) Long excludeId) {
        return Result.ok(driverService.checkLicenseNoExists(licenseNo, excludeId));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody Driver driver) {
        // 检查驾驶证号是否已存在
        if (driverService.checkLicenseNoExists(driver.getLicenseNo(), null)) {
            return Result.fail(409, "驾驶证号已存在");
        }

        return driverService.add(driver) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody Driver driver) {
        // 检查驾驶证号是否已存在（排除自身）
        if (driverService.checkLicenseNoExists(driver.getLicenseNo(), driver.getId())) {
            return Result.fail(409, "驾驶证号已存在");
        }

        return driverService.update(driver) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    @RequirePermission("biz:write")

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        return driverService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
