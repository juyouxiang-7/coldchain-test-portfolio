package com.example.coldchain.mapper;

import com.example.coldchain.pojo.DriverMessage;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface DriverMessageMapper {
    /** 按司机查消息（新的在前） */
    List<DriverMessage> listByDriverId(@Param("driverId") Long driverId);

    /** G5：未读消息数 */
    int countUnread(@Param("driverId") Long driverId);

    int insert(DriverMessage message);

    int markRead(@Param("id") Long id, @Param("driverId") Long driverId);
}
