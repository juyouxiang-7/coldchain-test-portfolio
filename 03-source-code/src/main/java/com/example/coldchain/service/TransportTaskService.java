package com.example.coldchain.service;

import com.example.coldchain.pojo.TransportTask;
import java.util.List;

public interface TransportTaskService {
    List<TransportTask> listAll();

    /** F3：按归属司机查询，taskStatus 为空返回全部 */
    List<TransportTask> listByDriverId(Long driverId, Integer taskStatus);

    TransportTask getById(Long id);
    TransportTask getByTaskNo(String taskNo);

    List<TransportTask> getByOrderNo(String orderNo);
    int add(TransportTask task);
    int update(TransportTask task);
    int delete(Long id);
}