package com.example.coldchain.service;

import com.example.coldchain.pojo.SysPermission;
import java.util.List;

public interface SysPermissionService {
    List<SysPermission> listAll();
    SysPermission getById(Long id);
    List<SysPermission> findByParentId(Long parentId);
    List<SysPermission> findByRoleId(Long roleId);
    SysPermission getByPermissionCode(String permissionCode);
    int add(SysPermission permission);
    int update(SysPermission permission);
    int delete(Long id);
    List<SysPermission> buildPermissionTree();
    List<SysPermission> findAll();
    List<String> findPermissionCodesByRoleId(Long roleId);

}
