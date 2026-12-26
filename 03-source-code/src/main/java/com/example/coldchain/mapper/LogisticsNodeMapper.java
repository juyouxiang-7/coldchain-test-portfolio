package com.example.coldchain.mapper;

import com.example.coldchain.pojo.LogisticsNode;
import org.apache.ibatis.annotations.Mapper;
import java.util.List;

@Mapper
public interface LogisticsNodeMapper {
    List<LogisticsNode> listAll();
    LogisticsNode getById(Long id);
    LogisticsNode getByNodeCode(String nodeCode);
    int insert(LogisticsNode node);
    int update(LogisticsNode node);
    int deleteById(Long id);

    /** BUG-132 批次·R4 文案对齐：引用计数 */
    int countRouteNodes(Long nodeId);
}
