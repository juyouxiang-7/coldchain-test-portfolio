package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.DriverMessageMapper;
import com.example.coldchain.pojo.DriverMessage;
import com.example.coldchain.service.DriverMessageService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
public class DriverMessageServiceImpl implements DriverMessageService {

    @Autowired
    private DriverMessageMapper driverMessageMapper;

    @Override
    public List<DriverMessage> listByDriverId(Long driverId) {
        return driverMessageMapper.listByDriverId(driverId);
    }

    @Override
    public int countUnread(Long driverId) {
        return driverMessageMapper.countUnread(driverId);
    }

    @Override
    public void send(Long driverId, Long taskId, String title, String content) {
        if (driverId == null) {
            return;
        }
        DriverMessage m = new DriverMessage();
        m.setDriverId(driverId);
        m.setTaskId(taskId);
        m.setTitle(title);
        m.setContent(content);
        driverMessageMapper.insert(m);
    }

    @Override
    public int markRead(Long id, Long driverId) {
        return driverMessageMapper.markRead(id, driverId);
    }
}
