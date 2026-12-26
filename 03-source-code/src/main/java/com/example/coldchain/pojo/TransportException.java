package com.example.coldchain.pojo;

import lombok.Data;
import java.time.LocalDateTime;

@Data
public class TransportException {
    private Long id;
    private Long taskId;
    private String exceptionType;
    private String exceptionDesc;
    private Integer handleStatus;
    private String handleResult;
    private String handler;
    private LocalDateTime exceptionTime;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}