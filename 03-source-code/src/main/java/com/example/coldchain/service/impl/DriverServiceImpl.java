package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.DriverMapper;
import com.example.coldchain.mapper.TransportTaskMapper;
import com.example.coldchain.mapper.VehicleMapper;
import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.DataSyncService;
import com.example.coldchain.service.DriverService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

@Service
public class DriverServiceImpl implements DriverService {

    /** BUG-83：进行中任务 = 待出发(0) + 运输中(1)，与 task_status INT 口径一致 */
    private static final Integer[] ONGOING_TASK_STATUSES = {
            StatusConstants.TASK_CREATED, StatusConstants.TASK_IN_TRANSIT
    };

    @Autowired
    private DriverMapper driverMapper;

    @Autowired
    private VehicleMapper vehicleMapper;

    @Autowired
    private TransportTaskMapper transportTaskMapper;

    @Autowired
    private DataSyncService dataSyncService;

    @Override
    public List<Driver> listAll() {
        return driverMapper.listAll();
    }

    @Override
    public Driver getById(Long id) {
        return driverMapper.getById(id);
    }

    @Override
    public Driver getByUsername(String username) {
        return driverMapper.getByUsername(username);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int add(Driver driver) {
        // 设置默认值
        if (driver.getStatus() == null || driver.getStatus().isEmpty()) {
            driver.setStatus(StatusConstants.DRIVER_ACTIVE);
        }
        if (driver.getMonthlyTasks() == null) {
            driver.setMonthlyTasks(0);
        }

        // 校验驾驶证号唯一性
        if (checkLicenseNoExists(driver.getLicenseNo(), null)) {
            throw new RuntimeException("驾驶证号【" + driver.getLicenseNo() + "】已存在");
        }

        // 校验绑定的车辆是否存在、是否已被占用、状态是否可用
        if (driver.getVehiclePlate() != null && !driver.getVehiclePlate().trim().isEmpty()) {
            String plate = driver.getVehiclePlate().trim();
            Vehicle vehicle = vehicleMapper.getByPlateNo(plate);
            if (vehicle == null) {
                throw new RuntimeException("车牌号【" + plate + "】不存在，请先录入车辆信息");
            }
            if (vehicle.getDriverId() != null) {
                Driver boundDriver = driverMapper.getById(vehicle.getDriverId());
                String boundDriverName = boundDriver != null ? boundDriver.getDriverName() : "未知司机";
                throw new RuntimeException("车辆【" + plate + "】已被司机【" + boundDriverName + "】绑定，请先解绑或更换车辆");
            }
            // 校验车辆状态：运输中的车辆不可绑定（BUG-40 修复；BUG-57 改用状态常量替代魔法值）
            if (vehicle.getVehicleStatus() == null || vehicle.getVehicleStatus() != StatusConstants.VEHICLE_IDLE) {
                throw new RuntimeException("车辆【" + plate + "】当前状态不可用（运输中的车辆不可绑定），请选择空闲车辆");
            }
        }

        // 插入司机
        int rows = driverMapper.insert(driver);

        // 通过数据同步服务处理车辆绑定（BUG-57 修复：显式传变更前车牌=null，修复同步被跳过）
        if (driver.getVehiclePlate() != null && !driver.getVehiclePlate().trim().isEmpty()) {
            dataSyncService.syncVehicleFromDriver(driver.getId(), null, driver.getVehiclePlate());
        }

        return rows;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int update(Driver driver) {
        // 先查出修改前的司机信息
        Driver oldDriver = driverMapper.getById(driver.getId());
        if (oldDriver == null) {
            throw new RuntimeException("司机不存在");
        }

        // 如果修改了驾驶证号，校验唯一性
        if (driver.getLicenseNo() != null && !driver.getLicenseNo().equals(oldDriver.getLicenseNo())) {
            if (checkLicenseNoExists(driver.getLicenseNo(), driver.getId())) {
                throw new RuntimeException("驾驶证号【" + driver.getLicenseNo() + "】已存在");
            }
        }

        // 状态变更时的业务处理
        if (driver.getStatus() != null && !driver.getStatus().equals(oldDriver.getStatus())) {
            String newStatus = driver.getStatus();
            String oldStatus = oldDriver.getStatus();

            // 离职状态：检查是否有进行中的任务
            if ("off".equals(newStatus)) {
                List<TransportTask> ongoingTasks = transportTaskMapper.getByDriverIdAndStatus(
                        driver.getId(), ONGOING_TASK_STATUSES);
                if (ongoingTasks != null && !ongoingTasks.isEmpty()) {
                    throw new RuntimeException("该司机有【" + ongoingTasks.size() + "】个未完成的任务，无法设为离职状态");
                }
                // 清空车辆绑定（通过数据同步服务）
                dataSyncService.unbindByDriverId(driver.getId());
                driver.setVehiclePlate(null);
            }

            // 休息/休假状态：检查是否有进行中的任务
            if ("rest".equals(newStatus) || "leave".equals(newStatus)) {
                List<TransportTask> ongoingTasks = transportTaskMapper.getByDriverIdAndStatus(
                        driver.getId(), ONGOING_TASK_STATUSES);
                if (ongoingTasks != null && !ongoingTasks.isEmpty()) {
                    throw new RuntimeException("该司机有【" + ongoingTasks.size() + "】个未完成的任务，无法设为休息/休假状态");
                }
            }
        }

        // 修改车辆绑定时的校验（如果车牌号发生了变化）
        String newPlate = driver.getVehiclePlate();
        String oldPlate = oldDriver.getVehiclePlate();

        if (newPlate != null && !newPlate.trim().isEmpty()) {
            String newPlateTrim = newPlate.trim();
            // 车牌号发生了变化
            if (oldPlate == null || !oldPlate.equals(newPlateTrim)) {
                // BUG-117：FOR UPDATE 行锁串行化并发绑车（check-then-act 原本无锁，
                // 两个事务同时读到「空闲未占用」→ 都通过 → 后写覆盖 + 前者车牌残留 = 双向撕裂）。
                // 锁内当前读拿到提交后的最新占用状态，第二个事务必然在校验处被拒。
                Vehicle newVehicle = vehicleMapper.selectByPlateNoForUpdate(newPlateTrim);
                if (newVehicle == null) {
                    throw new RuntimeException("车牌号【" + newPlateTrim + "】不存在，请先录入车辆信息");
                }
                // 校验新车牌是否已被其他司机占用
                if (newVehicle.getDriverId() != null && !newVehicle.getDriverId().equals(driver.getId())) {
                    Driver boundDriver = driverMapper.getById(newVehicle.getDriverId());
                    String boundDriverName = boundDriver != null ? boundDriver.getDriverName() : "未知司机";
                    throw new RuntimeException("车辆【" + newPlateTrim + "】已被司机【" + boundDriverName + "】绑定，请先解绑或更换车辆");
                }
                // 校验新车状态可用：只有空闲(0)可绑，运输中(1)不可绑
                // （BUG-57：BUG-40 修复时只改了 add 路径，update 路径条件仍写反——
                //   空闲车辆编辑绑定时被拒、文案"请选择运行中的车辆"语义颠倒）
                if (newVehicle.getVehicleStatus() == null || newVehicle.getVehicleStatus() != StatusConstants.VEHICLE_IDLE) {
                    throw new RuntimeException("车辆【" + newPlateTrim + "】当前状态不可用（运输中的车辆不可绑定），请选择空闲车辆");
                }
            }
        } else if (newPlate != null && newPlate.trim().isEmpty()) {
            // 清空了车牌号：置为null。
            // BUG-69：仅 setVehiclePlate(null) 会被 mapper 动态 update 的 <if test="vehiclePlate!=null"> 吞置空
            // （BUG-62/57 同款坑第三处），必须走专用 SQL 直接置 NULL，否则司机侧车牌残留造成双向撕裂
            driver.setVehiclePlate(null);
            driverMapper.clearVehiclePlateById(driver.getId());
        }

        // 执行更新
        int rows = driverMapper.update(driver);

        // 通过数据同步服务处理车辆绑定（BUG-57 修复：显式传变更前车牌，修复"重查已更新数据→判定无变化→跳过同步"）
        dataSyncService.syncVehicleFromDriver(driver.getId(), oldDriver.getVehiclePlate(), driver.getVehiclePlate());

        return rows;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int delete(Long id) {
        // BUG-128：先判存在，避免"不存在"被报成 500「删除失败」
        if (driverMapper.getById(id) == null) {
            throw new RuntimeException("司机不存在或已被删除：" + id);
        }
        // 删除司机时检查是否有关联的运输任务
        List<TransportTask> allTasks = transportTaskMapper.listAll();
        if (allTasks != null) {
            long ongoingCount = allTasks.stream()
                    .filter(t -> t.getDriverId() != null && t.getDriverId().equals(id))
                    .filter(t -> t.getTaskStatus() != null && (t.getTaskStatus() == 0 || t.getTaskStatus() == 1))
                    .count();
            if (ongoingCount > 0) {
                throw new RuntimeException("该司机有【" + ongoingCount + "】个未完成的任务，无法删除");
            }
        }

        // 通过数据同步服务解除车辆绑定
        dataSyncService.unbindByDriverId(id);

        return driverMapper.deleteById(id);
    }

    @Override
    public long count() {
        return driverMapper.count();
    }

    @Override
    public Map<String, Object> listByPage(String keyword, String status, String licenseType,
                                          int pageNum, int pageSize) {
        int offset = (pageNum - 1) * pageSize;
        List<Driver> list = driverMapper.listByPage(keyword, status, licenseType, offset, pageSize);
        long total = driverMapper.countByCondition(keyword, status, licenseType);

        Map<String, Object> result = new HashMap<>();
        result.put("list", list);
        result.put("total", total);
        result.put("pageNum", pageNum);
        result.put("pageSize", pageSize);
        return result;
    }

    @Override
    public boolean checkLicenseNoExists(String licenseNo, Long excludeId) {
        Driver driver = driverMapper.getByLicenseNo(licenseNo);
        if (driver == null) {
            return false;
        }
        if (excludeId != null && driver.getId().equals(excludeId)) {
            return false;
        }
        return true;
    }
}