package com.example.coldchain.mapper;

import com.example.coldchain.pojo.SysRolePermission;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface SysRolePermissionMapper {
    List<SysRolePermission> findByRoleId(Long roleId);
    List<SysRolePermission> findByPermissionId(Long permissionId);
    int insert(SysRolePermission rolePermission);
    int batchInsert(@Param("list") List<SysRolePermission> list);
    int deleteByRoleId(Long roleId);
    int deleteByRoleIdAndPermissionId(@Param("roleId") Long roleId, @Param("permissionId") Long permissionId);
    int deleteByPermissionId(Long permissionId);
}
