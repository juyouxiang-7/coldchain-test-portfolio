package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.Supplier;
import com.example.coldchain.service.SupplierService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/supplier")
public class SupplierController {

    @Autowired
    private SupplierService supplierService;

    @GetMapping("/list")
    public Result<List<Supplier>> list(
            @RequestParam(required = false) String keyword,
            @RequestParam(required = false) Integer status) {
        List<Supplier> list;
        if (keyword != null && !keyword.isEmpty()) {
            list = supplierService.searchByKeyword(keyword);
        } else if (status != null) {
            list = supplierService.searchByStatus(status);
        } else {
            list = supplierService.listAll();
        }
        return Result.ok(list);
    }

    /**
     * 根据ID查询供应商详情
     * GET /supplier/{id}
     */
    @GetMapping("/{id}")
    public Result<Supplier> getById(@PathVariable Long id) {
        return Result.ok(supplierService.getById(id));
    }

    /**
     * 新增供应商
     * POST /supplier/add
     */
    @RequirePermission("biz:write")
    @PostMapping("/add")
    public Result<Void> add(@RequestBody Supplier supplier) {
        return supplierService.add(supplier) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    /**
     * 修改供应商
     * PUT /supplier/update
     */
    @RequirePermission("biz:write")
    @PutMapping("/update")
    public Result<Void> update(@RequestBody Supplier supplier) {
        return supplierService.update(supplier) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    /**
     * 删除供应商
     * DELETE /supplier/{id}
     */
    @RequirePermission("biz:write")
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        return supplierService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
