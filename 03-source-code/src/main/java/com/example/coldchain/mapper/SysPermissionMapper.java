package com.example.coldchain.mapper;

import com.example.coldchain.pojo.SysPermission;
import org.apache.ibatis.annotations.Mapper;
import java.util.List;

@Mapper
public interface SysPermissionMapper {
    List<SysPermission> findAll();
    SysPermission getById(Long id);
    List<SysPermission> findByParentId(Long parentId);
    List<SysPermission> findByRoleId(Long roleId);
    List<String> findPermissionCodesByRoleId(Long roleId);
    SysPermission getByPermissionCode(String permissionCode);
    int insert(SysPermission permission);
    int update(SysPermission permission);
    int delete(Long id);
    int deleteByParentId(Long parentId);
}
