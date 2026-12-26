package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.TransportExceptionMapper;
import com.example.coldchain.mapper.TransportTaskMapper;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.service.TransportTaskService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.util.List;

@Service
public class TransportTaskServiceImpl implements TransportTaskService {

    @Autowired
    private TransportTaskMapper transportTaskMapper;

    // BUG-48 修复：transport_exception.task_id 外键引用任务，删任务前必须级联清理
    @Autowired
    private TransportExceptionMapper transportExceptionMapper;

    @Override
    public List<TransportTask> listAll() {
        return transportTaskMapper.listAll();
    }

    @Override
    public List<TransportTask> listByDriverId(Long driverId, Integer taskStatus) {
        return transportTaskMapper.listByDriverId(driverId, taskStatus);
    }

    @Override
    public TransportTask getById(Long id) {
        return transportTaskMapper.getById(id);
    }

    @Override
    public TransportTask getByTaskNo(String taskNo) {
        return transportTaskMapper.getByTaskNo(taskNo);
    }

    @Override
    public List<TransportTask> getByOrderNo(String orderNo) {
        return transportTaskMapper.getByOrderNo(orderNo);
    }

    @Override
    public int add(TransportTask task) {
        return transportTaskMapper.insert(task);
    }

    @Override
    public int update(TransportTask task) {
        return transportTaskMapper.update(task);
    }

    @Override
    @Transactional
    public int delete(Long id) {
        // F-08：软删除（仅置 deleted=1），异常/温控历史保留可追溯；回收站支持恢复
        return transportTaskMapper.deleteById(id);
    }
}