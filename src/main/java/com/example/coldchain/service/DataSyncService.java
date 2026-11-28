package com.example.coldchain.service;

import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.Vehicle;

/**
 * 数据同步服务 - 解决司机与车辆双向关联的数据一致性问题
 * 解决问题 P3：双向关联数据不同步
 */
public interface DataSyncService {

    /**
     * 同步：根据司机变更同步车辆绑定（BUG-53 修复：显式传入变更前车牌，
     * 不再从库重查——调用方往往已把新车牌写库，重查会导致永远判定"无变化"而跳过同步）
     * @param driverId 司机 id
     * @param oldPlate 变更前车牌（首次绑定为 null）
     * @param newPlate 变更后车牌（清空绑定为 null/空串）
     */
    void syncVehicleFromDriver(Long driverId, String oldPlate, String newPlate);

    /**
     * 同步：根据车辆变更同步司机绑定（BUG-64 修复：显式传变更前 driverId，
     * 不再从库重查——调用方往往已把新 driverId 写库，重查导致永远判定"无变化"而跳过同步。
     * 与 syncVehicleFromDriver 同款方案，BUG-57 车辆→司机方向补全）
     * @param vehicleId 车辆 id
     * @param plateNo   车牌号
     * @param oldDriverId 变更前 driverId（首次绑定为 null）
     * @param newDriverId 变更后 driverId（解绑为 null）
     */
    void syncDriverFromVehicle(Long vehicleId, String plateNo, Long oldDriverId, Long newDriverId);

    /**
     * 解除司机与车辆的双向绑定
     * @param driverId 司机ID
     * @param vehiclePlate 车牌号
     */
    void unbindDriverAndVehicle(Long driverId, String vehiclePlate);

    /**
     * 解除司机与车辆的双向绑定（通过司机ID）
     * @param driverId 司机ID
     */
    void unbindByDriverId(Long driverId);

    /**
     * 解除司机与车辆的双向绑定（通过车牌号）
     * @param vehiclePlate 车牌号
     */
    void unbindByVehiclePlate(String vehiclePlate);

    /**
     * 校验司机和车辆的绑定关系是否一致
     * @param driverId 司机ID
     * @param vehiclePlate 车牌号
     * @return true=一致，false=不一致
     */
    boolean isBindingConsistent(Long driverId, String vehiclePlate);

    /**
     * 修复所有不一致的绑定关系（批量修复用）
     * @return 修复的记录数
     */
    int repairAllInconsistentBindings();
}