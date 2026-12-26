package com.example.coldchain.mapper;

import com.example.coldchain.pojo.TransportRoute;
import org.apache.ibatis.annotations.Mapper;
import java.util.List;

@Mapper
public interface TransportRouteMapper {
    List<TransportRoute> listAll();
    TransportRoute getById(Long id);
    TransportRoute getByName(String routeName);
    int insert(TransportRoute route);
    int update(TransportRoute route);
    int deleteById(Long id);

    /** BUG-132 批次·R4 文案对齐：引用计数 */
    int countTasks(Long routeId);
    int countRouteNodes(Long routeId);
}