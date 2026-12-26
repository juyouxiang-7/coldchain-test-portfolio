package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.VehicleService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.util.List;

@RestController
@RequestMapping("/vehicle")
public class VehicleController {
    @Autowired
    private VehicleService vehicleService;

    @GetMapping("/list")
    public Result<List<Vehicle>> list(){
        return Result.ok(vehicleService.listAll());
    }

    // 新增：获取单个车辆详情（前端调用 /vehicle/get/{id}）
    @GetMapping("/get/{id}")
    public Result<Vehicle> getById(@PathVariable Long id){
        return Result.ok(vehicleService.getById(id));
    }

    // 保留原有的获取接口（前端未使用）
    @GetMapping("/{id}")
    public Result<Vehicle> getByIdAlt(@PathVariable Long id){
        return Result.ok(vehicleService.getById(id));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody Vehicle vehicle){
        return vehicleService.add(vehicle) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    // 第 46 行：更新接口使用了 @PutMapping
    @RequirePermission("biz:write")
    @PutMapping("/update")
    public Result<Void> update(@RequestBody Vehicle vehicle){
        return vehicleService.update(vehicle) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    // 新增：删除接口（前端调用 /vehicle/delete/{id}）
    @RequirePermission("biz:write")
    @DeleteMapping("/delete/{id}")
    public Result<Void> delete(@PathVariable Long id){
        return vehicleService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }

    // 保留原有的删除接口（前端未使用）
    @RequirePermission("biz:write")
    @DeleteMapping("/{id}")
    public Result<Void> deleteAlt(@PathVariable Long id){
        return vehicleService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
