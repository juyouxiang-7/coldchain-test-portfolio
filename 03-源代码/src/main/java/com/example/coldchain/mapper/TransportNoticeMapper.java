package com.example.coldchain.mapper;

import com.example.coldchain.pojo.TransportNotice;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface TransportNoticeMapper {
    List<TransportNotice> listAll();
    List<TransportNotice> listByRead(@Param("isRead") Integer isRead);
    int countUnread();
    int insert(TransportNotice notice);
    int markRead(@Param("id") Long id);
    /** F-02 联动：异常单处理完成 → 对应通知自动已读 */
    int markReadByException(@Param("exceptionId") Long exceptionId);
}
