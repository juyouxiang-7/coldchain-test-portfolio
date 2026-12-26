package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.TransportRouteMapper;
import com.example.coldchain.pojo.TransportRoute;
import com.example.coldchain.service.TransportRouteService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class TransportRouteServiceImpl implements TransportRouteService {

    @Autowired
    private TransportRouteMapper transportRouteMapper;

    @Override
    public List<TransportRoute> listAll() {
        return transportRouteMapper.listAll();
    }

    @Override
    public TransportRoute getById(Long id) {
        return transportRouteMapper.getById(id);
    }

    @Override
    public int add(TransportRoute route) {
        // BUG-129：路线名称 trim 后非空
        String name = requireName(route.getRouteName());
        route.setRouteName(name);
        // BUG-127：与供应商/仓库/节点统一查重
        checkNameUnique(name, null);
        return transportRouteMapper.insert(route);
    }

    @Override
    public int update(TransportRoute route) {
        // 部分更新场景不校验（字段为 null 表示不改该列）
        if (route.getRouteName() != null) {
            String name = requireName(route.getRouteName());
            route.setRouteName(name);
            checkNameUnique(name, route.getId());
        }
        return transportRouteMapper.update(route);
    }

    @Override
    public int delete(Long id) {
        // BUG-128：先判存在，避免"不存在"被报成 500「删除失败」
        if (transportRouteMapper.getById(id) == null) {
            throw new RuntimeException("运输路线不存在或已被删除：" + id);
        }
        // R4 文案对齐（BUG-132 批次）：引用计数前置于删除（与 supplier/goods 口径一致）
        int refTasks = transportRouteMapper.countTasks(id);
        int refNodes = transportRouteMapper.countRouteNodes(id);
        if (refTasks + refNodes > 0) {
            StringBuilder msg = new StringBuilder("该路线被");
            if (refTasks > 0) msg.append("【").append(refTasks).append("】个运输任务");
            if (refTasks > 0 && refNodes > 0) msg.append("、");
            if (refNodes > 0) msg.append("【").append(refNodes).append("】个路线节点");
            msg.append("引用，无法删除");
            throw new RuntimeException(msg.toString());
        }
        return transportRouteMapper.deleteById(id);
    }

    private String requireName(String name) {
        if (name == null || name.trim().isEmpty()) {
            throw new RuntimeException("路线名称（routeName）不能为空");
        }
        return name.trim();
    }

    private void checkNameUnique(String name, Long selfId) {
        TransportRoute exist = transportRouteMapper.getByName(name);
        if (exist != null && (selfId == null || !exist.getId().equals(selfId))) {
            throw new RuntimeException("路线名称【" + name + "】已存在");
        }
    }
}