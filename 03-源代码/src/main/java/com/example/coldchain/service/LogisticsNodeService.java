package com.example.coldchain.service;

import com.example.coldchain.pojo.LogisticsNode;
import java.util.List;

public interface LogisticsNodeService {
    List<LogisticsNode> listAll();
    LogisticsNode getById(Long id);
    LogisticsNode getByNodeCode(String nodeCode);
    int add(LogisticsNode node);
    int update(LogisticsNode node);
    int delete(Long id);
}
