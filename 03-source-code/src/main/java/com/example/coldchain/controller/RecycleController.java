package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.*;

/** F-08：回收站——查看与恢复已软删除的供应商/商品/运输任务（仅管理员） */
@RestController
@RequestMapping("/recycle")
public class RecycleController {

    @Autowired
    private com.example.coldchain.mapper.SupplierMapper supplierMapper;

    @Autowired
    private com.example.coldchain.mapper.GoodsMapper goodsMapper;

    @Autowired
    private com.example.coldchain.mapper.TransportTaskMapper transportTaskMapper;

    /** type = supplier | goods | task */
    @RequirePermission("system:manage")
    @GetMapping("/list")
    public Result<List<Map<String, Object>>> list(@RequestParam String type) {
        List<Map<String, Object>> data = new ArrayList<>();
        if ("supplier".equals(type)) {
            for (com.example.coldchain.pojo.Supplier s : supplierMapper.listDeleted()) {
                data.add(row(s.getId(), s.getSupplierName()));
            }
        } else if ("goods".equals(type)) {
            for (com.example.coldchain.pojo.Goods g : goodsMapper.listDeleted()) {
                data.add(row(g.getId(), g.getGoodsName()));
            }
        } else if ("task".equals(type)) {
            for (com.example.coldchain.pojo.TransportTask t : transportTaskMapper.listDeleted()) {
                data.add(row(t.getId(), t.getTaskNo()));
            }
        }
        return Result.ok(data);
    }

    @RequirePermission("system:manage")
    @PostMapping("/{type}/{id}/restore")
    public Result<Void> restore(@PathVariable String type, @PathVariable Long id) {
        int rows = 0;
        if ("supplier".equals(type)) rows = supplierMapper.restore(id);
        else if ("goods".equals(type)) rows = goodsMapper.restore(id);
        else if ("task".equals(type)) rows = transportTaskMapper.restore(id);
        else return Result.fail(400, "未知的数据类型：" + type);
        return rows > 0 ? Result.ok("已恢复", null) : Result.fail(404, "记录不存在或未被删除");
    }

    private Map<String, Object> row(Long id, String name) {
        Map<String, Object> m = new HashMap<>();
        m.put("id", id);
        m.put("name", name);
        return m;
    }
}
