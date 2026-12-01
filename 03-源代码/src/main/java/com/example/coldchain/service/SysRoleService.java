package com.example.coldchain.service;

import com.example.coldchain.pojo.SysRole;
import java.util.List;

public interface SysRoleService {
    List<SysRole> listAll();
    SysRole getById(Long id);
    SysRole getByRoleCode(String roleCode);
    int add(SysRole role);
    int update(SysRole role);
    int delete(Long id);
    boolean checkRoleCodeExists(String roleCode);
    boolean isRoleInUse(Long roleId);

    /** BUG-132：统计某角色下的用户数（0 视为无），用于「系统至少保留一个管理员」守卫 */
    int countUsersByRoleId(Long roleId);

    /**
     * BUG-110：建角色 + 批量授权必须在同一事务。
     * 原 Controller 先 add 角色再 batchAssignPermissions，两步无事务——
     * 授权失败（如权限 id 不存在撞 FK）时角色已落库且不回滚，留下零授权的孤儿角色。
     */
    int addWithPermissions(SysRole role, List<Long> permissionIds);
}
