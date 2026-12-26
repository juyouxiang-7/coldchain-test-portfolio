package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.TransportNoticeMapper;
import com.example.coldchain.pojo.TransportNotice;
import com.example.coldchain.service.TransportNoticeService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
public class TransportNoticeServiceImpl implements TransportNoticeService {

    @Autowired
    private TransportNoticeMapper transportNoticeMapper;

    @Override
    public List<TransportNotice> list(Integer isRead) {
        return transportNoticeMapper.listByRead(isRead);
    }

    @Override
    public int countUnread() {
        return transportNoticeMapper.countUnread();
    }

    @Override
    public int markRead(Long id) {
        return transportNoticeMapper.markRead(id);
    }

    @Override
    public void createForException(Long exceptionId, Long taskId, String content) {
        TransportNotice n = new TransportNotice();
        n.setExceptionId(exceptionId);
        n.setTaskId(taskId);
        n.setTitle("温控越界告警");
        n.setContent(content);
        transportNoticeMapper.insert(n);
    }

    @Override
    public void markReadByException(Long exceptionId) {
        transportNoticeMapper.markReadByException(exceptionId);
    }
}
