package com.example.coldchain.pojo;

import lombok.Data;
import java.time.LocalDateTime;

/** G5：司机端任务变更消息 */
@Data
public class DriverMessage {
    private Long id;
    private Long driverId;
    private Long taskId;
    private String title;
    private String content;
    private Integer isRead;
    private LocalDateTime createTime;
}
