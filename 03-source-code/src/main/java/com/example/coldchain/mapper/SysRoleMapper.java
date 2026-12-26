package com.example.coldchain.mapper;

import com.example.coldchain.pojo.SysRole;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface SysRoleMapper {
    List<SysRole> findAll();
    SysRole getById(Long id);
    SysRole getByRoleCode(String roleCode);
    int insert(SysRole role);
    int update(SysRole role);
    int delete(Long id);
    Integer countUsersByRoleId(Long roleId);
}
