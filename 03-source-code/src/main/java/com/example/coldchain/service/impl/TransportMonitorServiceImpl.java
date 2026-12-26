package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.TransportMonitorMapper;
import com.example.coldchain.pojo.TransportMonitor;
import com.example.coldchain.service.TransportMonitorService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class TransportMonitorServiceImpl implements TransportMonitorService {

    @Autowired
    private TransportMonitorMapper transportMonitorMapper;

    @Override
    public List<TransportMonitor> listAll() {
        return transportMonitorMapper.listAll();
    }

    @Override
    public List<TransportMonitor> listByTaskId(Long taskId) {
        return transportMonitorMapper.listByTaskId(taskId);
    }

    @Override
    public int add(TransportMonitor monitor) {
        return transportMonitorMapper.insert(monitor);
    }
}