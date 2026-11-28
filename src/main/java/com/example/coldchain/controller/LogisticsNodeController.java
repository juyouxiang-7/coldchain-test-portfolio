package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.LogisticsNode;
import com.example.coldchain.service.LogisticsNodeService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/logisticsNode")

public class LogisticsNodeController {

    @Autowired
    private LogisticsNodeService logisticsNodeService;

    @GetMapping("/list")
    public Result<List<LogisticsNode>> list() {
        return Result.ok(logisticsNodeService.listAll());
    }

    @GetMapping("/{id}")
    public Result<LogisticsNode> getById(@PathVariable Long id) {
        return Result.ok(logisticsNodeService.getById(id));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody LogisticsNode node) {
        return logisticsNodeService.add(node) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody LogisticsNode node) {
        return logisticsNodeService.update(node) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    @RequirePermission("biz:write")

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        return logisticsNodeService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
