package com.example.coldchain.service.impl;

import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.mapper.DriverMapper;
import com.example.coldchain.mapper.TransportTaskMapper;
import com.example.coldchain.mapper.VehicleMapper;
import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.pojo.Vehicle;
import com.example.coldchain.service.DataSyncService;
import com.example.coldchain.service.VehicleService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Collectors;

@Service
public class VehicleServiceImpl implements VehicleService {

    @Autowired
    private VehicleMapper vehicleMapper;

    @Autowired
    private DriverMapper driverMapper;

    @Autowired
    private TransportTaskMapper transportTaskMapper;

    @Autowired
    private DataSyncService dataSyncService;

    @Override
    public List<Vehicle> listAll() {
        return vehicleMapper.listAll();
    }

    @Override
    public Vehicle getById(Long id) {
        return vehicleMapper.getById(id);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int add(Vehicle vehicle) {
        // BUG-129：车牌号 trim 后非空（NOT NULL 拦不住空格；前端 `!plateNo` 也拦不住 "   "）
        String plateNo = requirePlate(vehicle.getPlateNo());
        vehicle.setPlateNo(plateNo);
        // 校验车牌号唯一性
        Vehicle existing = vehicleMapper.getByPlateNo(plateNo);
        if (existing != null) {
            throw new RuntimeException("车牌号 " + plateNo + " 已存在");
        }

        // 绑定司机时校验司机是否存在、状态是否可用
        if (vehicle.getDriverId() != null) {
            Driver driver = driverMapper.getById(vehicle.getDriverId());
            if (driver == null) {
                throw new RuntimeException("司机ID【" + vehicle.getDriverId() + "】不存在");
            }
            // BUG-65：状态判断走归一化口径，兼容存量数字 '1'/'0'
            if (!StatusConstants.isActiveDriver(driver.getStatus())) {
                throw new RuntimeException("司机【" + driver.getDriverName() + "】当前状态为【" + driver.getStatus() + "】，无法绑定车辆");
            }
            if (driver.getVehiclePlate() != null && !driver.getVehiclePlate().isEmpty()) {
                throw new RuntimeException("司机【" + driver.getDriverName() + "】已绑定车辆【" + driver.getVehiclePlate() + "】，请先解绑");
            }
        }

        // 温控区间合理性校验
        if (vehicle.getTempMin() != null && vehicle.getTempMax() != null) {
            if (vehicle.getTempMin().compareTo(vehicle.getTempMax()) > 0) {
                throw new RuntimeException("温控下限不能大于温控上限");
            }
        }

        int rows = vehicleMapper.insert(vehicle);

        if (vehicle.getDriverId() != null && rows > 0) {
            // BUG-64：新增场景变更前 driverId 必为 null
            dataSyncService.syncDriverFromVehicle(vehicle.getId(), vehicle.getPlateNo(), null, vehicle.getDriverId());
        }

        return rows;
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int update(Vehicle vehicle) {
        Vehicle oldVehicle = vehicleMapper.getById(vehicle.getId());
        if (oldVehicle == null) {
            throw new RuntimeException("车辆不存在");
        }

        // 校验车牌号唯一性
        if (vehicle.getPlateNo() != null && !vehicle.getPlateNo().equals(oldVehicle.getPlateNo())) {
            Vehicle existing = vehicleMapper.getByPlateNo(vehicle.getPlateNo());
            if (existing != null) {
                throw new RuntimeException("车牌号 " + vehicle.getPlateNo() + " 已被其他车辆使用");
            }
        }

        // 司机变更校验
        Long newDriverId = vehicle.getDriverId();
        Long oldDriverId = oldVehicle.getDriverId();

        if (newDriverId != null && (oldDriverId == null || !newDriverId.equals(oldDriverId))) {
            // BUG-97：与司机侧口径统一——运输中的车辆不可变更绑定。
            // 原实现只在 DriverServiceImpl 校验（司机页绑车被拒），车辆页绑司机可绕过，同一操作换个入口结果相反。
            Integer effectiveStatus = vehicle.getVehicleStatus() != null
                    ? vehicle.getVehicleStatus() : oldVehicle.getVehicleStatus();
            if (effectiveStatus == null || effectiveStatus != StatusConstants.VEHICLE_IDLE) {
                String plate = vehicle.getPlateNo() != null ? vehicle.getPlateNo() : oldVehicle.getPlateNo();
                throw new RuntimeException("车辆【" + plate + "】当前状态不可用（运输中的车辆不可绑定司机），请选择空闲车辆");
            }
            Driver newDriver = driverMapper.getById(newDriverId);
            if (newDriver == null) {
                throw new RuntimeException("司机ID【" + newDriverId + "】不存在");
            }
            if (!StatusConstants.isActiveDriver(newDriver.getStatus())) {
                throw new RuntimeException("司机【" + newDriver.getDriverName() + "】当前状态为【" + newDriver.getStatus() + "】，无法绑定车辆");
            }
            String currentPlate = vehicle.getPlateNo() != null ? vehicle.getPlateNo() : oldVehicle.getPlateNo();
            if (newDriver.getVehiclePlate() != null && !newDriver.getVehiclePlate().isEmpty()
                    && !newDriver.getVehiclePlate().equals(currentPlate)) {
                throw new RuntimeException("司机【" + newDriver.getDriverName() + "】已绑定车辆【" + newDriver.getVehiclePlate() + "】，请先解绑");
            }
        }

        // 车辆状态变更时检查未完成任务
        Integer newStatus = vehicle.getVehicleStatus();
        Integer oldStatus = oldVehicle.getVehicleStatus();
        if (newStatus != null && !newStatus.equals(oldStatus)) {
            if (newStatus == 0) {
                List<TransportTask> allTasks = transportTaskMapper.listAll();
                List<TransportTask> ongoingTasks = new ArrayList<>();
                if (allTasks != null) {
                    ongoingTasks = allTasks.stream()
                            .filter(t -> t.getVehicleId() != null && t.getVehicleId().equals(vehicle.getId()))
                            .filter(t -> t.getTaskStatus() != null && (t.getTaskStatus() == 0 || t.getTaskStatus() == 1))
                            .collect(Collectors.toList());
                }
                if (!ongoingTasks.isEmpty()) {
                    throw new RuntimeException("该车辆有【" + ongoingTasks.size() + "】个未完成的任务，无法设为闲置状态");
                }
            }
        }

        // 温控区间校验
        BigDecimal tempMin = vehicle.getTempMin() != null ? vehicle.getTempMin() : oldVehicle.getTempMin();
        BigDecimal tempMax = vehicle.getTempMax() != null ? vehicle.getTempMax() : oldVehicle.getTempMax();
        if (tempMin != null && tempMax != null && tempMin.compareTo(tempMax) > 0) {
            throw new RuntimeException("温控下限不能大于温控上限");
        }

        int rows = vehicleMapper.update(vehicle);
        // BUG-64 补全：解绑场景 vehicleMapper.update 的 <if test="driverId!=null"> 吞置 NULL，
        // 必须走专用清绑 SQL 才能把 driver_id 真正置空
        if (vehicle.getDriverId() == null && oldVehicle != null && oldVehicle.getDriverId() != null) {
            vehicleMapper.clearDriverByPlateNo(vehicle.getPlateNo()); // BUG-64：按车牌清绑（clearDriverByDriverId 按司机清，传 vehicleId 语义错位 0 行命中）
        }
        // BUG-64：update 在同步前已写库，必须显式传变更前 driverId（oldVehicle 即变更前快照）
        dataSyncService.syncDriverFromVehicle(vehicle.getId(), vehicle.getPlateNo(),
                oldVehicle != null ? oldVehicle.getDriverId() : null, vehicle.getDriverId());

        return rows;
    }

    /** BUG-129：车牌号是车辆唯一业务标识，trim 后不得为空 */
    private String requirePlate(String plateNo) {
        if (plateNo == null || plateNo.trim().isEmpty()) {
            throw new RuntimeException("车牌号不能为空");
        }
        return plateNo.trim();
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public int delete(Long id) {
        Vehicle vehicle = vehicleMapper.getById(id);
        if (vehicle == null) {
            throw new RuntimeException("车辆不存在");
        }

        // 检查是否有未完成的任务
        List<TransportTask> allTasks = transportTaskMapper.listAll();
        if (allTasks != null) {
            long ongoingCount = allTasks.stream()
                    .filter(t -> t.getVehicleId() != null && t.getVehicleId().equals(id))
                    .filter(t -> t.getTaskStatus() != null && (t.getTaskStatus() == 0 || t.getTaskStatus() == 1))
                    .count();
            if (ongoingCount > 0) {
                throw new RuntimeException("该车辆有【" + ongoingCount + "】个未完成的任务，无法删除");
            }
        }

        dataSyncService.unbindByVehiclePlate(vehicle.getPlateNo());
        return vehicleMapper.deleteById(id);
    }

    @Override
    public long count() {
        return vehicleMapper.count();
    }
}