package com.example.coldchain.service.impl;

import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.Goods;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.DriverService;
import com.example.coldchain.service.ExcelImportService;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.VehicleService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** F-04：逐行复用既有单条新增的校验（service.add），任一行失败整批回滚 */
@Service
public class ExcelImportServiceImpl implements ExcelImportService {

    @Autowired private GoodsService goodsService;
    @Autowired private DriverService driverService;
    @Autowired private VehicleService vehicleService;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> importRows(String type, List<Map<String, Object>> rows) {
        List<Map<String, Object>> errors = new ArrayList<>();
        int successCount = 0;

        for (int i = 0; i < rows.size(); i++) {
            Map<String, Object> row = rows.get(i);
            int rowNo = i + 1; // Excel 行号从 1 开始（表头为第 0 行）
            try {
                switch (type) {
                    case "goods": goodsService.add(toGoods(row)); break;
                    case "driver": driverService.add(toDriver(row)); break;
                    case "vehicle": vehicleService.add(toVehicle(row)); break;
                    default: throw new IllegalArgumentException("未知导入类型：" + type);
                }
                successCount++;
            } catch (Exception e) {
                errors.add(errorFor(rowNo, e));
            }
        }

        if (!errors.isEmpty()) {
            // 抛异常触发 @Transactional 全量回滚（含前面已成功插入的行）
            throw new ImportValidationException(errors);
        }
        Map<String, Object> result = new HashMap<>();
        result.put("successCount", successCount);
        result.put("total", rows.size());
        return result;
    }

    /** F-04：把异常转成人类可读的行错误（不暴露 MyBatis/SQL 堆栈） */
    private Map<String, Object> errorFor(int rowNo, Exception e) {
        String msg = e.getMessage() != null ? e.getMessage() : "";
        String reason;
        java.util.regex.Matcher col = java.util.regex.Pattern
                .compile("Column '([^']+)' cannot be null").matcher(msg);
        if (col.find()) {
            reason = "字段 " + col.group(1) + " 不能为空";
        } else if (msg.contains("Duplicate entry")) {
            java.util.regex.Matcher dup = java.util.regex.Pattern
                    .compile("Duplicate entry '([^']+)'").matcher(msg);
            reason = "数据已存在" + (dup.find() ? "：" + dup.group(1) : "");
        } else if (msg.contains("Data truncated") || msg.contains("Incorrect")) {
            reason = "字段格式非法（数值/日期字段请按模板填写）";
        } else if (!msg.isEmpty() && msg.length() < 120 && !msg.contains("\n")) {
            reason = msg; // service 层的业务校验文案（重名/必填等）直接透出
        } else {
            reason = "数据校验失败";
        }
        Map<String, Object> err = new HashMap<>();
        err.put("row", rowNo);
        err.put("reason", reason);
        return err;
    }

    private Goods toGoods(Map<String, Object> r) {
        Goods g = new Goods();
        g.setGoodsNo(str(r.get("goodsNo")));
        g.setGoodsName(str(r.get("goodsName")));
        g.setGoodsCategory(str(r.get("goodsCategory")));
        g.setSupplierId(longVal(r.get("supplierId")));
        g.setStandardTemp(dec(r.get("standardTemp")));
        g.setStandardHumidity(intVal(r.get("standardHumidity")));
        g.setShelfLife(intVal(r.get("shelfLife")));
        g.setUnit(str(r.get("unit")));
        g.setPrice(dec(r.get("price")));
        g.setStock(intVal(r.get("stock")));
        g.setStatus(intVal(r.get("status")) == null ? 1 : intVal(r.get("status")));
        return g;
    }

    private Driver toDriver(Map<String, Object> r) {
        Driver d = new Driver();
        d.setDriverName(str(r.get("driverName")));
        d.setPhone(str(r.get("phone")));
        d.setLicenseNo(str(r.get("licenseNo")));
        d.setLicenseType(str(r.get("licenseType")));
        d.setAge(intVal(r.get("age")));
        d.setDrivingYears(intVal(r.get("drivingYears")));
        d.setStatus(str(r.get("status")) == null ? "active" : str(r.get("status")));
        d.setNationality(str(r.get("nationality")) == null ? "中国" : str(r.get("nationality")));
        d.setVehiclePlate(str(r.get("vehiclePlate")));
        return d;
    }

    private Vehicle toVehicle(Map<String, Object> r) {
        Vehicle v = new Vehicle();
        v.setPlateNo(str(r.get("plateNo")));
        v.setVehicleType(str(r.get("vehicleType")));
        v.setMaxLoad(dec(r.get("maxLoad")));
        v.setTempMin(dec(r.get("tempMin")));
        v.setTempMax(dec(r.get("tempMax")));
        v.setDriverId(longVal(r.get("driverId")));
        v.setVehicleStatus(intVal(r.get("vehicleStatus")) == null ? 0 : intVal(r.get("vehicleStatus")));
        return v;
    }

    private String str(Object v) { return v == null ? null : String.valueOf(v).trim(); }
    private Integer intVal(Object v) {
        if (v == null || String.valueOf(v).trim().isEmpty()) return null;
        return Integer.valueOf(String.valueOf(v).trim());
    }
    private Long longVal(Object v) {
        if (v == null || String.valueOf(v).trim().isEmpty()) return null;
        return Long.valueOf(String.valueOf(v).trim());
    }
    private BigDecimal dec(Object v) {
        if (v == null || String.valueOf(v).trim().isEmpty()) return null;
        return new BigDecimal(String.valueOf(v).trim());
    }
}
