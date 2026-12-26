package com.example.coldchain.pojo;

import lombok.Data;
import java.time.LocalDateTime;

/** F-02：温控越界告警通知 */
@Data
public class TransportNotice {
    private Long id;
    private Long exceptionId;
    private Long taskId;
    private String title;
    private String content;
    private Integer isRead;
    private LocalDateTime createTime;
}
