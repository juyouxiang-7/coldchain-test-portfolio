package com.example.coldchain.mapper;

import com.example.coldchain.pojo.TransportException;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface TransportExceptionMapper {
    List<TransportException> listAll();
    TransportException getById(Long id);
    List<TransportException> listByTaskId(Long taskId);
    int insert(TransportException exception);
    int update(TransportException exception);
    int deleteByTaskId(Long taskId);

    /** G6：任务是否存在未处理的指定类型异常（防断档告警重复生成） */
    int countOpenByType(@Param("taskId") Long taskId, @Param("exceptionType") String exceptionType);
}