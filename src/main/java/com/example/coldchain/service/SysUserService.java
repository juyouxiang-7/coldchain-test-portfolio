package com.example.coldchain.service;

import com.example.coldchain.pojo.SysUser;
import java.util.List;

public interface SysUserService {
    List<SysUser> listAll();
    SysUser getById(Long id);
    SysUser getByUsername(String username);
    boolean add(SysUser user);
    boolean update(SysUser user);
    boolean delete(Long id);
    SysUser login(String username, String password);
}
