package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.LogisticsNodeMapper;
import com.example.coldchain.pojo.LogisticsNode;
import com.example.coldchain.service.LogisticsNodeService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class LogisticsNodeServiceImpl implements LogisticsNodeService {

    @Autowired
    private LogisticsNodeMapper logisticsNodeMapper;

    @Override
    public List<LogisticsNode> listAll() {
        return logisticsNodeMapper.listAll();
    }

    @Override
    public LogisticsNode getById(Long id) {
        return logisticsNodeMapper.getById(id);
    }

    @Override
    public LogisticsNode getByNodeCode(String nodeCode) {
        return logisticsNodeMapper.getByNodeCode(nodeCode);
    }

    @Override
    public int add(LogisticsNode node) {
        // BUG-129：编码与名称都必须 trim 后非空（NOT NULL 拦不住空串/空格）
        String code = requireText(node.getNodeCode(), "节点编码");
        String nodeName = requireText(node.getNodeName(), "节点名称");
        node.setNodeCode(code);
        node.setNodeName(nodeName);
        // BUG-127：nodeCode 是唯一标识，重复会让溯源节点匹配命中多条（原 getByNodeCode 定义未调用）
        checkCodeUnique(code, null);
        return logisticsNodeMapper.insert(node);
    }

    @Override
    public int update(LogisticsNode node) {
        // 部分更新场景不校验（字段为 null 表示不改该列）
        if (node.getNodeCode() != null) {
            String code = requireText(node.getNodeCode(), "节点编码");
            node.setNodeCode(code);
            checkCodeUnique(code, node.getId());
        }
        if (node.getNodeName() != null) {
            node.setNodeName(requireText(node.getNodeName(), "节点名称"));
        }
        return logisticsNodeMapper.update(node);
    }

    @Override
    public int delete(Long id) {
        // BUG-128：先判存在，避免"不存在"被报成 500「删除失败」
        if (logisticsNodeMapper.getById(id) == null) {
            throw new RuntimeException("物流节点不存在或已被删除：" + id);
        }
        // R4 文案对齐（BUG-132 批次）：引用计数前置于删除（与 supplier/goods 口径一致）
        int refRoutes = logisticsNodeMapper.countRouteNodes(id);
        if (refRoutes > 0) {
            throw new RuntimeException("该节点被【" + refRoutes + "】条运输路线引用，无法删除");
        }
        return logisticsNodeMapper.deleteById(id);
    }

    private String requireText(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new RuntimeException(label + "不能为空");
        }
        return value.trim();
    }

    private void checkCodeUnique(String code, Long selfId) {
        LogisticsNode exist = logisticsNodeMapper.getByNodeCode(code);
        if (exist != null && (selfId == null || !exist.getId().equals(selfId))) {
            throw new RuntimeException("节点编码【" + code + "】已存在");
        }
    }
}
