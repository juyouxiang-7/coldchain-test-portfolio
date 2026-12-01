package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.TransportRoute;
import com.example.coldchain.service.TransportRouteService;
import com.example.coldchain.service.WarehouseService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import java.util.List;

@RestController
@RequestMapping("/route")

public class TransportRouteController {
    @Autowired
    private TransportRouteService routeService;

    @Autowired
    private WarehouseService warehouseService;

    /**
     * BUG-94：路线起止仓库引用校验。
     * 原 insert 语句漏了 start/end_warehouse_id，导致新建路线永远不落仓库关联、外键形同虚设，
     * 传不存在的仓库 ID 也能 200。这里补业务层校验，让调用方拿到可读的 400。
     */
    private String validateWarehouses(TransportRoute route) {
        if (route.getStartWarehouseId() != null && warehouseService.getById(route.getStartWarehouseId()) == null) {
            return "起点仓库不存在：" + route.getStartWarehouseId();
        }
        if (route.getEndWarehouseId() != null && warehouseService.getById(route.getEndWarehouseId()) == null) {
            return "终点仓库不存在：" + route.getEndWarehouseId();
        }
        return null;
    }

    @GetMapping("/list")
    public Result<List<TransportRoute>> list(){
        return Result.ok(routeService.listAll());
    }

    @GetMapping("/{id}")
    public Result<TransportRoute> getById(@PathVariable Long id){
        return Result.ok(routeService.getById(id));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody TransportRoute route){
        // BUG-113：原实现只校验仓库存在，路线名/起终点缺失照常落库（route_name=null 的无名路线）
        if (route.getRouteName() == null || route.getRouteName().trim().isEmpty()) {
            return Result.fail(400, "路线名称（routeName）不能为空");
        }
        if (route.getStartPoint() == null || route.getStartPoint().trim().isEmpty()
                || route.getEndPoint() == null || route.getEndPoint().trim().isEmpty()) {
            return Result.fail(400, "起点（startPoint）与终点（endPoint）不能为空");
        }
        String invalid = validateWarehouses(route);
        if (invalid != null) {
            return Result.fail(400, invalid);
        }
        return routeService.add(route) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody TransportRoute route){
        // BUG-113 同族：update 路径同样要求路线名/起终点非空
        if (route.getId() == null) {
            return Result.fail(400, "缺少路线ID（id）");
        }
        if (route.getRouteName() == null || route.getRouteName().trim().isEmpty()) {
            return Result.fail(400, "路线名称（routeName）不能为空");
        }
        if (route.getStartPoint() == null || route.getStartPoint().trim().isEmpty()
                || route.getEndPoint() == null || route.getEndPoint().trim().isEmpty()) {
            return Result.fail(400, "起点（startPoint）与终点（endPoint）不能为空");
        }
        String invalid = validateWarehouses(route);
        if (invalid != null) {
            return Result.fail(400, invalid);
        }
        return routeService.update(route) > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    @RequirePermission("biz:write")

    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id){
        // BUG-119：重复删除同一 id 时 0 行命中，原实现兜 500「删除失败」语义误导
        // （资源明明已经不在了）。改为 404 明确告知不存在或已删除。
        int rows = routeService.delete(id);
        if (rows > 0) {
            return Result.ok("删除成功", null);
        }
        return routeService.getById(id) == null
                ? Result.fail(404, "路线不存在或已删除")
                : Result.fail(500, "删除失败");
    }
}
