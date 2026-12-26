package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.Warehouse;
import com.example.coldchain.service.WarehouseService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.util.List;

@RestController
@RequestMapping("/warehouse")
public class WarehouseController {
    @Autowired
    private WarehouseService warehouseService;

    @GetMapping("/list")
    public Result<List<Warehouse>> list(){
        return Result.ok(warehouseService.listAll());
    }

    @GetMapping("/{id}")
    public Result<Warehouse> getById(@PathVariable Long id){
        return Result.ok(warehouseService.getById(id));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody Warehouse warehouse){
        return warehouseService.add(warehouse) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody Warehouse warehouse){
        return warehouseService.update(warehouse) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    @RequirePermission("biz:write")

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id){
        return warehouseService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
