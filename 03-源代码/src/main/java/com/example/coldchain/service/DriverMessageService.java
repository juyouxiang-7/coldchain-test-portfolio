package com.example.coldchain.service;

import com.example.coldchain.pojo.DriverMessage;
import java.util.List;

/** G5：司机端任务变更消息 */
public interface DriverMessageService {
    List<DriverMessage> listByDriverId(Long driverId);
    int countUnread(Long driverId);
    void send(Long driverId, Long taskId, String title, String content);
    int markRead(Long id, Long driverId);
}
