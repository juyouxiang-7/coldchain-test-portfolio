package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.Goods;
import com.example.coldchain.service.GoodsService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/goods")

public class GoodsController {

    @Autowired
    private GoodsService goodsService;

    /**
     * 查询货物列表
     * 支持按关键词和分类筛选
     * GET /goods/list?keyword=牛肉&category=肉类
     */
    @GetMapping("/list")
    public Result<List<Goods>> list(
            @RequestParam(required = false) String keyword,
            @RequestParam(required = false) String category) {
        List<Goods> list;
        if (keyword != null && !keyword.isEmpty()) {
            list = goodsService.searchByKeyword(keyword);
        } else if (category != null && !category.isEmpty()) {
            list = goodsService.searchByCategory(category);
        } else {
            list = goodsService.listAll();
        }
        return Result.ok(list);
    }

    /**
     * 根据ID查询货物详情
     * GET /goods/{id}
     */
    @GetMapping("/{id}")
    public Result<Goods> getById(@PathVariable Long id) {
        return Result.ok(goodsService.getById(id));
    }

    /**
     * 新增货物
     * POST /goods/add
     */
    @RequirePermission("biz:write")
    @PostMapping("/add")
    public Result<Void> add(@RequestBody Goods goods) {
        return goodsService.add(goods) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    /**
     * 修改货物
     * PUT /goods/update
     */
    @RequirePermission("biz:write")
    @PutMapping("/update")
    public Result<Void> update(@RequestBody Goods goods) {
        return goodsService.update(goods) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    /**
     * 删除货物
     * DELETE /goods/{id}
     */
    @RequirePermission("biz:write")
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        return goodsService.delete(id) > 0 ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
