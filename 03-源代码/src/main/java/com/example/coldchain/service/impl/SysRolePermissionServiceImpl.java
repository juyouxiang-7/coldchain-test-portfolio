package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.SysRolePermissionMapper;
import com.example.coldchain.pojo.SysRolePermission;
import com.example.coldchain.service.SysRolePermissionService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.ArrayList;
import java.util.List;

@Service
public class SysRolePermissionServiceImpl implements SysRolePermissionService {

    @Autowired
    private SysRolePermissionMapper sysRolePermissionMapper;

    @Override
    public List<SysRolePermission> findByRoleId(Long roleId) {
        return sysRolePermissionMapper.findByRoleId(roleId);
    }

    @Override
    public List<SysRolePermission> findByPermissionId(Long permissionId) {
        return sysRolePermissionMapper.findByPermissionId(permissionId);
    }

    @Override
    public int assignPermission(Long roleId, Long permissionId) {
        SysRolePermission rolePermission = new SysRolePermission();
        rolePermission.setRoleId(roleId);
        rolePermission.setPermissionId(permissionId);
        return sysRolePermissionMapper.insert(rolePermission);
    }

    @Override
    public int batchAssignPermissions(Long roleId, List<Long> permissionIds) {
        List<SysRolePermission> list = new ArrayList<>();
        for (Long permissionId : permissionIds) {
            SysRolePermission rolePermission = new SysRolePermission();
            rolePermission.setRoleId(roleId);
            rolePermission.setPermissionId(permissionId);
            list.add(rolePermission);
        }
        return sysRolePermissionMapper.batchInsert(list);
    }

    @Override
    public int removePermission(Long roleId, Long permissionId) {
        return sysRolePermissionMapper.deleteByRoleIdAndPermissionId(roleId, permissionId);
    }

    @Override
    public int removeAllPermissions(Long roleId) {
        return sysRolePermissionMapper.deleteByRoleId(roleId);
    }

    @Override
    public int removeByPermissionId(Long permissionId) {
        return sysRolePermissionMapper.deleteByPermissionId(permissionId);
    }
}
