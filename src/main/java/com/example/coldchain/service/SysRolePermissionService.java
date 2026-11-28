package com.example.coldchain.service;

import com.example.coldchain.pojo.SysRolePermission;
import java.util.List;

public interface SysRolePermissionService {
    List<SysRolePermission> findByRoleId(Long roleId);
    List<SysRolePermission> findByPermissionId(Long permissionId);
    int assignPermission(Long roleId, Long permissionId);
    int batchAssignPermissions(Long roleId, List<Long> permissionIds);
    int removePermission(Long roleId, Long permissionId);
    int removeAllPermissions(Long roleId);
    int removeByPermissionId(Long permissionId);
}
