package com.example.coldchain.mapper;

import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface SysUserPermissionMapper {

    @Select("SELECT permission_code FROM sys_user_permission WHERE user_id = #{userId}")
    List<String> findPermissionCodesByUserId(@Param("userId") Long userId);

    @Insert("INSERT INTO sys_user_permission(user_id, permission_code, create_time) VALUES(#{userId}, #{permissionCode}, NOW())")
    int insert(@Param("userId") Long userId, @Param("permissionCode") String permissionCode);

    @Delete("DELETE FROM sys_user_permission WHERE user_id = #{userId}")
    int deleteByUserId(@Param("userId") Long userId);

    @Delete("DELETE FROM sys_user_permission WHERE user_id = #{userId} AND permission_code = #{permissionCode}")
    int deleteByUserIdAndCode(@Param("userId") Long userId, @Param("permissionCode") String permissionCode);
}