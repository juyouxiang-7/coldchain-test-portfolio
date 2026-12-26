package com.example.coldchain.mapper;

import com.example.coldchain.pojo.SysAuditLog;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface SysAuditLogMapper {
    int insert(SysAuditLog log);

    /**
     * RQ-06① 审计检索支持时间范围（含头含尾）：
     * startTime / endTime 均为 yyyy-MM-dd（endTime 由 SQL 侧 +1 天转半开区间）
     */
    List<SysAuditLog> list(@Param("operator") String operator,
                           @Param("endpoint") String endpoint,
                           @Param("startTime") String startTime,
                           @Param("endTime") String endTime);

    /** RQ-07：审计真分页（先筛后分页），与 count 同条件；offset/size 由调用方换算 */
    List<SysAuditLog> page(@Param("operator") String operator,
                           @Param("endpoint") String endpoint,
                           @Param("startTime") String startTime,
                           @Param("endTime") String endTime,
                           @Param("offset") int offset,
                           @Param("size") int size);

    /** RQ-07：与 page 同条件的总数（分页条展示用） */
    int count(@Param("operator") String operator,
              @Param("endpoint") String endpoint,
              @Param("startTime") String startTime,
              @Param("endTime") String endTime);
}
