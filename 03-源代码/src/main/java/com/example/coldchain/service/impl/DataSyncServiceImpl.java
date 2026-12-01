package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.DriverMapper;
import com.example.coldchain.mapper.DriverVehicleLogMapper;
import com.example.coldchain.mapper.VehicleMapper;
import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.DriverVehicleLog;
import com.example.coldchain.pojo.SysUser;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.DataSyncService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

import javax.servlet.http.HttpSession;
import java.util.List;

/**
 * 数据同步服务实现 - 解决司机与车辆双向关联的数据一致性问题
 */
@Service
public class DataSyncServiceImpl implements DataSyncService {

    @Autowired
    private DriverMapper driverMapper;

    @Autowired
    private VehicleMapper vehicleMapper;

    @Autowired
    private DriverVehicleLogMapper driverVehicleLogMapper;

    /**
     * 绑定变更流水（遗留项批次③，R8 TC-AUDIT-002 归档项落实）。
     * 审计辅助动作：写入失败只记日志不阻断绑定主流程（同事务内 catch，
     * 异常不穿代理边界，不会触发 rollback-only）。
     */
    private void logBinding(Long driverId, String plate, String action, String detail) {
        try {
            DriverVehicleLog log = new DriverVehicleLog();
            log.setDriverId(driverId);
            log.setVehiclePlate(plate);
            log.setAction(action);
            log.setDetail(detail);
            log.setOperator(currentOperator());
            driverVehicleLogMapper.insert(log);
        } catch (Exception e) {
            // 流水写入失败不阻断绑定主流程
        }
    }

    /** 操作人归属：B 端取登录名（小写归一），H5/C 端记角色:ID，无会话记 system */
    private String currentOperator() {
        try {
            ServletRequestAttributes attrs =
                    (ServletRequestAttributes) RequestContextHolder.getRequestAttributes();
            if (attrs != null) {
                HttpSession session = attrs.getRequest().getSession(false);
                if (session != null) {
                    Object loginUser = session.getAttribute("loginUser");
                    if (loginUser instanceof SysUser && ((SysUser) loginUser).getUsername() != null) {
                        return ((SysUser) loginUser).getUsername().toLowerCase();
                    }
                    for (String key : new String[]{"loginDriver", "loginSupplier", "loginStaff", "loginCustomer"}) {
                        Object v = session.getAttribute(key);
                        if (v != null) {
                            return key.replace("login", "").toLowerCase() + ":" + v;
                        }
                    }
                }
            }
        } catch (Exception ignore) {
            // 无请求上下文（定时任务/修复脚本）时归 system
        }
        return "system";
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void syncVehicleFromDriver(Long driverId, String oldPlate, String newPlate) {
        if (driverId == null) {
            return;
        }

        // 没有变化，直接返回（oldPlate 由调用方显式传入变更前值，BUG-53/57 修复）
        if (oldPlate == null && newPlate == null) {
            return;
        }
        if (oldPlate != null && newPlate != null && oldPlate.equals(newPlate)) {
            return;
        }

        // 情况1：清空了车牌号
        if (newPlate == null || newPlate.trim().isEmpty()) {
            if (oldPlate != null && !oldPlate.isEmpty()) {
                Vehicle oldVehicle = vehicleMapper.getByPlateNo(oldPlate);
                if (oldVehicle != null && driverId.equals(oldVehicle.getDriverId())) {
                    vehicleMapper.clearDriverByPlateNo(oldPlate); // BUG-53：专用解绑 SQL，动态 update 会吞掉置 NULL
                    logBinding(driverId, oldPlate, "UNBIND", "司机侧清空车牌（原 " + oldPlate + "）");
                }
            }
            return;
        }

        String newPlateTrim = newPlate.trim();

        // 情况2：绑定了新车牌
        Vehicle newVehicle = vehicleMapper.getByPlateNo(newPlateTrim);
        if (newVehicle == null) {
            throw new RuntimeException("车牌号【" + newPlateTrim + "】不存在，无法同步绑定");
        }

        // 情况3：解绑旧车牌
        boolean changed = false;
        if (oldPlate != null && !oldPlate.isEmpty() && !oldPlate.equals(newPlateTrim)) {
            vehicleMapper.clearDriverByDriverId(driverId); // BUG-53：按司机清绑（含历史残留的多车绑定），动态 update 会吞掉置 NULL
            changed = true;
        }

        // 绑定新车牌
        newVehicle.setDriverId(driverId);
        vehicleMapper.update(newVehicle);
        // 流水：换绑记 CHANGE（含旧值→新值），全新绑定记 BIND
        logBinding(driverId, newPlateTrim,
                changed ? "CHANGE" : "BIND",
                (changed ? "旧 " + oldPlate + " → " : "") + "新 " + newPlateTrim);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void syncDriverFromVehicle(Long vehicleId, String plateNo, Long oldDriverId, Long newDriverId) {
        if (vehicleId == null || plateNo == null) {
            return;
        }
        // oldDriverId 由调用方显式传入变更前值（BUG-64：重查已被调用方更新的库 → 永远判定无变化）
        if (oldDriverId == null && newDriverId == null) {
            return;
        }
        if (oldDriverId != null && newDriverId != null && oldDriverId.equals(newDriverId)) {
            return;
        }

        // 没有变化，直接返回
        if (oldDriverId == null && newDriverId == null) {
            return;
        }
        if (oldDriverId != null && newDriverId != null && oldDriverId.equals(newDriverId)) {
            return;
        }

        // 情况1：清空了司机绑定
        if (newDriverId == null) {
            if (oldDriverId != null) {
                Driver oldDriver = driverMapper.getById(oldDriverId);
                if (oldDriver != null && plateNo.equals(oldDriver.getVehiclePlate())) {
                    // BUG-62 修复：动态 update 的 <if test="vehiclePlate!=null"> 吞置空，
                    // 解绑必须走专用 SQL（BUG-57 同款坑，车辆→司机方向漏修的两处）
                    driverMapper.clearVehiclePlateById(oldDriver.getId());
                    logBinding(oldDriverId, plateNo, "UNBIND", "车辆侧清空司机（原 " + plateNo + "）");
                }
            }
            return;
        }

        // 情况2：绑定了新司机
        Driver newDriver = driverMapper.getById(newDriverId);
        if (newDriver == null) {
            throw new RuntimeException("司机ID【" + newDriverId + "】不存在，无法同步绑定");
        }

        // 情况3：解绑旧司机
        boolean changedVehicle = false;
        if (oldDriverId != null && !oldDriverId.equals(newDriverId)) {
            Driver oldDriver = driverMapper.getById(oldDriverId);
            if (oldDriver != null && plateNo.equals(oldDriver.getVehiclePlate())) {
                driverMapper.clearVehiclePlateById(oldDriver.getId()); // BUG-62：专用解绑 SQL，动态 update 吞置空
                changedVehicle = true;
            }
        }

        // 绑定新司机
        newDriver.setVehiclePlate(plateNo);
        driverMapper.update(newDriver);
        logBinding(newDriverId, plateNo,
                changedVehicle ? "CHANGE" : "BIND",
                (changedVehicle ? "旧司机 " + oldDriverId + " → " : "") + "新司机 " + newDriverId);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void unbindDriverAndVehicle(Long driverId, String vehiclePlate) {
        if (driverId != null) {
            unbindByDriverId(driverId);
        }
        if (vehiclePlate != null && !vehiclePlate.isEmpty()) {
            unbindByVehiclePlate(vehiclePlate);
        }
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void unbindByDriverId(Long driverId) {
        Driver driver = driverMapper.getById(driverId);
        if (driver != null) {
            String vehiclePlate = driver.getVehiclePlate();
            if (vehiclePlate != null && !vehiclePlate.isEmpty()) {
                vehicleMapper.clearDriverByPlateNo(vehiclePlate); // BUG-53：专用解绑 SQL
            }
            driverMapper.clearVehiclePlateById(driverId); // BUG-53：专用解绑 SQL
            logBinding(driverId, vehiclePlate, "UNBIND", "按司机ID解绑" +
                    (vehiclePlate != null ? "（" + vehiclePlate + "）" : ""));
        }
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void unbindByVehiclePlate(String vehiclePlate) {
        Vehicle vehicle = vehicleMapper.getByPlateNo(vehiclePlate);
        if (vehicle != null) {
            Long driverId = vehicle.getDriverId();
            if (driverId != null) {
                Driver driver = driverMapper.getById(driverId);
                if (driver != null && vehiclePlate.equals(driver.getVehiclePlate())) {
                    driverMapper.clearVehiclePlateById(driverId); // BUG-53：专用解绑 SQL
                }
            }
            vehicleMapper.clearDriverByPlateNo(vehiclePlate); // BUG-53：专用解绑 SQL
            logBinding(driverId, vehiclePlate, "UNBIND", "按车牌解绑（" + vehiclePlate + "）");
        }
    }

    @Override
    public boolean isBindingConsistent(Long driverId, String vehiclePlate) {
        if (driverId == null && (vehiclePlate == null || vehiclePlate.isEmpty())) {
            return true; // 都为空，一致
        }

        Driver driver = driverMapper.getById(driverId);
        Vehicle vehicle = vehicleMapper.getByPlateNo(vehiclePlate);

        if (driver == null && vehicle == null) {
            return true;
        }

        if (driver == null || vehicle == null) {
            return false;
        }

        String driverVehiclePlate = driver.getVehiclePlate();
        Long vehicleDriverId = vehicle.getDriverId();

        // 双向校验
        boolean driverMatches = (driverVehiclePlate == null && vehiclePlate == null) ||
                (driverVehiclePlate != null && driverVehiclePlate.equals(vehiclePlate));
        boolean vehicleMatches = (vehicleDriverId == null && driverId == null) ||
                (vehicleDriverId != null && vehicleDriverId.equals(driverId));

        return driverMatches && vehicleMatches;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int repairAllInconsistentBindings() {
        int fixedCount = 0;

        // 1. 修复：司机有 vehiclePlate 但车辆没有对应 driverId 的情况
        List<Driver> allDrivers = driverMapper.listAll();
        for (Driver driver : allDrivers) {
            String vehiclePlate = driver.getVehiclePlate();
            if (vehiclePlate != null && !vehiclePlate.isEmpty()) {
                Vehicle vehicle = vehicleMapper.getByPlateNo(vehiclePlate);
                if (vehicle != null) {
                    Long vehicleDriverId = vehicle.getDriverId();
                    if (vehicleDriverId == null || !vehicleDriverId.equals(driver.getId())) {
                        // 修复车辆表的 driverId
                        vehicle.setDriverId(driver.getId());
                        vehicleMapper.update(vehicle);
                        fixedCount++;
                    }
                } else {
                    // 车牌号不存在，清空司机的绑定
                    driver.setVehiclePlate(null);
                    driverMapper.update(driver);
                    fixedCount++;
                }
            }
        }

        // 2. 修复：车辆有 driverId 但司机没有对应 vehiclePlate 的情况
        List<Vehicle> allVehicles = vehicleMapper.listAll();
        for (Vehicle vehicle : allVehicles) {
            Long driverId = vehicle.getDriverId();
            if (driverId != null) {
                Driver driver = driverMapper.getById(driverId);
                if (driver != null) {
                    String driverVehiclePlate = driver.getVehiclePlate();
                    if (driverVehiclePlate == null || !driverVehiclePlate.equals(vehicle.getPlateNo())) {
                        // 修复司机表的 vehiclePlate
                        driver.setVehiclePlate(vehicle.getPlateNo());
                        driverMapper.update(driver);
                        fixedCount++;
                    }
                } else {
                    // 司机不存在，清空车辆的绑定
                    vehicleMapper.clearDriverByPlateNo(vehicle.getPlateNo()); // BUG-53：专用解绑 SQL
                    fixedCount++;
                }
            }
        }

        return fixedCount;
    }
}