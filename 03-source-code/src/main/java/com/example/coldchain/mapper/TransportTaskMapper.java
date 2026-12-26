package com.example.coldchain.mapper;

import com.example.coldchain.pojo.TransportTask;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface TransportTaskMapper {
    List<TransportTask> listAll();

    /** F3：按归属司机查询（driver_id 索引），taskStatus 为空返回全部 */
    List<TransportTask> listByDriverId(@Param("driverId") Long driverId,
                                       @Param("taskStatus") Integer taskStatus);

    TransportTask getById(Long id);
    TransportTask getByTaskNo(String taskNo);

    List<TransportTask> getByOrderNo(String orderNo);
    int insert(TransportTask task);
    int update(TransportTask task);
    int deleteById(Long id);

    /** BUG-83：按车牌+状态查询进行中任务（状态为 task_status 数值 0/1/2/3） */
    List<TransportTask> getByVehiclePlateAndStatus(@Param("plateNo") String plateNo,
                                                   @Param("statuses") Integer[] statuses);

    /** BUG-83：按司机+状态查询进行中任务（状态为 task_status 数值 0/1/2/3） */
    List<TransportTask> getByDriverIdAndStatus(@Param("driverId") Long id,
                                               @Param("statuses") Integer[] statuses);

    /** F-08 回收站：所有已软删除记录 */
    List<TransportTask> listDeleted();

    /** F-08 回收站：恢复 */
    int restore(@Param("id") Long id);
}