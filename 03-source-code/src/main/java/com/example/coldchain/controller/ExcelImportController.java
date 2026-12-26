package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.service.ExcelImportService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

/** F-04：Excel 批量导入（前端 xlsx 解析后提交 JSON；后端全量校验 + 全量入库或全量回滚） */
@RestController
@RequestMapping("/import")
public class ExcelImportController {

    @Autowired
    private ExcelImportService excelImportService;

    /** type = goods | driver | vehicle */
    @RequirePermission("biz:write")
    @PostMapping("/{type}")
    public Result<Map<String, Object>> importRows(@PathVariable String type,
                                                  @RequestBody Map<String, Object> body) {
        Object rowsObj = body.get("rows");
        if (!(rowsObj instanceof List)) {
            return Result.fail(400, "缺少 rows 数组");
        }
        List<Map<String, Object>> rows = (List<Map<String, Object>>) rowsObj;
        if (rows.isEmpty()) {
            return Result.fail(400, "导入数据为空");
        }
        try {
            Map<String, Object> result = excelImportService.importRows(type, rows);
            return Result.ok("导入成功，共入库 " + result.get("successCount") + " 条", result);
        } catch (ExcelImportService.ImportValidationException e) {
            return Result.fail(400, "校验失败，共 " + e.getErrors().size() + " 行有误，本次未入库任何数据", e.toResult());
        }
    }
}
