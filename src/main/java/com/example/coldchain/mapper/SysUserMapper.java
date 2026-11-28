package com.example.coldchain.mapper;

import com.example.coldchain.pojo.SysUser;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface SysUserMapper {
    // 查询所有用户
    List<SysUser> listAll();

    // 根据ID查询
    SysUser selectById(@Param("id") Long id);

    // 根据用户名查询（登录用）
    SysUser selectByUsername(@Param("username") String username);

    // 新增用户
    int insert(SysUser user);

    // 更新用户
    int update(SysUser user);

    // 删除用户
    int deleteById(@Param("id") Long id);
}