package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.SysPermissionMapper;
import com.example.coldchain.pojo.SysPermission;
import com.example.coldchain.service.SysPermissionService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;
import java.util.stream.Collectors;

@Service
public class SysPermissionServiceImpl implements SysPermissionService {

    @Autowired
    private SysPermissionMapper sysPermissionMapper;

    @Override
    public List<SysPermission> listAll() {
        return sysPermissionMapper.findAll();
    }

    @Override
    public SysPermission getById(Long id) {
        return sysPermissionMapper.getById(id);
    }

    @Override
    public List<SysPermission> findByParentId(Long parentId) {
        return sysPermissionMapper.findByParentId(parentId);
    }

    @Override
    public List<SysPermission> findByRoleId(Long roleId) {
        return sysPermissionMapper.findByRoleId(roleId);
    }

    @Override
    public SysPermission getByPermissionCode(String permissionCode) {
        return sysPermissionMapper.getByPermissionCode(permissionCode);
    }

    @Override
    public int add(SysPermission permission) {
        if (permission.getStatus() == null) {
            permission.setStatus(1);
        }
        if (permission.getSortOrder() == null) {
            permission.setSortOrder(0);
        }
        return sysPermissionMapper.insert(permission);
    }

    @Override
    public int update(SysPermission permission) {
        return sysPermissionMapper.update(permission);
    }

    @Override
    public int delete(Long id) {
        return sysPermissionMapper.delete(id);
    }

    @Override
    public List<SysPermission> buildPermissionTree() {
        List<SysPermission> allPermissions = sysPermissionMapper.findAll();
        return allPermissions.stream()
                .filter(p -> p.getParentId() == null || p.getParentId() == 0)
                .map(root -> {
                    root.setType(1);
                    List<SysPermission> children = allPermissions.stream()
                            .filter(p -> root.getId().equals(p.getParentId()))
                            .collect(Collectors.toList());
                    return root;
                })
                .collect(Collectors.toList());
    }
    @Override
    public List<SysPermission> findAll() {
        return sysPermissionMapper.findAll();
    }

    @Override
    public List<String> findPermissionCodesByRoleId(Long roleId) {
        return sysPermissionMapper.findPermissionCodesByRoleId(roleId);
    }

}
