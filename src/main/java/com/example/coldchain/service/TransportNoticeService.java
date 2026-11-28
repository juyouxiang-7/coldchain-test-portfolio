package com.example.coldchain.service;

import com.example.coldchain.pojo.TransportNotice;
import java.util.List;

/** F-02：温控越界告警通知 */
public interface TransportNoticeService {
    List<TransportNotice> list(Integer isRead);
    int countUnread();
    int markRead(Long id);
    void createForException(Long exceptionId, Long taskId, String content);
    void markReadByException(Long exceptionId);
}
