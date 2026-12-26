package com.example.coldchain.service;

import com.example.coldchain.pojo.TransportMonitor;
import java.util.List;

public interface TransportMonitorService {
    List<TransportMonitor> listAll();
    List<TransportMonitor> listByTaskId(Long taskId);
    int add(TransportMonitor monitor);
}