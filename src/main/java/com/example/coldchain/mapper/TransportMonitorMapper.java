package com.example.coldchain.mapper;

import com.example.coldchain.pojo.TransportMonitor;
import org.apache.ibatis.annotations.Mapper;
import java.util.List;

@Mapper
public interface TransportMonitorMapper {
    List<TransportMonitor> listAll();
    List<TransportMonitor> listByTaskId(Long taskId);
    int insert(TransportMonitor monitor);
}