package com.example.coldchain.service;

import com.example.coldchain.pojo.TransportException;
import java.util.List;
import java.util.Map;

public interface TransportExceptionService {
    List<TransportException> listAll();
    List<TransportException> listByTaskId(Long taskId);
    int add(TransportException exception);
    int update(TransportException exception);
    TransportException getById(Long id);
    Map<String, Object> getContext(Long id);

    /** G6：任务是否存在未处理的指定类型异常 */
    int countOpenByType(Long taskId, String exceptionType);
}