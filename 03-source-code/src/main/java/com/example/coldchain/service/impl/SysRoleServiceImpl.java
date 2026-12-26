package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.SysRoleMapper;
import com.example.coldchain.pojo.SysRole;
import com.example.coldchain.service.SysRoleService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class SysRoleServiceImpl implements SysRoleService {

    @Autowired
    private SysRoleMapper sysRoleMapper;

    @Autowired
    private com.example.coldchain.service.SysRolePermissionService sysRolePermissionService;

    @Override
    public List<SysRole> listAll() {
        return sysRoleMapper.findAll();
    }

    @Override
    public SysRole getById(Long id) {
        return sysRoleMapper.getById(id);
    }

    @Override
    public SysRole getByRoleCode(String roleCode) {
        return sysRoleMapper.getByRoleCode(roleCode);
    }

    @Override
    public int add(SysRole role) {
        if (checkRoleCodeExists(role.getRoleCode())) {
            throw new RuntimeException("角色编码已存在");
        }
        return sysRoleMapper.insert(role);
    }

    @Override
    @org.springframework.transaction.annotation.Transactional(rollbackFor = Exception.class)
    public int addWithPermissions(SysRole role, List<Long> permissionIds) {
        int rows = add(role);
        if (permissionIds != null && !permissionIds.isEmpty()) {
            // 授权失败（FK 违反等）时异常向上抛，整体回滚角色插入（BUG-110）
            sysRolePermissionService.batchAssignPermissions(role.getId(), permissionIds);
        }
        return rows;
    }

    @Override
    public int update(SysRole role) {
        SysRole existingRole = sysRoleMapper.getById(role.getId());
        if (existingRole == null) {
            return 0;
        }

        if (!existingRole.getRoleCode().equals(role.getRoleCode())) {
            if (checkRoleCodeExists(role.getRoleCode())) {
                throw new RuntimeException("角色编码已存在");
            }
        }

        return sysRoleMapper.update(role);
    }

    @Override
    public int delete(Long id) {
        if (isRoleInUse(id)) {
            throw new RuntimeException("该角色已被用户使用，无法删除");
        }
        return sysRoleMapper.delete(id);
    }

    @Override
    public boolean checkRoleCodeExists(String roleCode) {
        return sysRoleMapper.getByRoleCode(roleCode) != null;
    }

    @Override
    public boolean isRoleInUse(Long roleId) {
        Integer count = sysRoleMapper.countUsersByRoleId(roleId);
        return count != null && count > 0;
    }

    @Override
    public int countUsersByRoleId(Long roleId) {
        Integer count = sysRoleMapper.countUsersByRoleId(roleId);
        return count != null ? count : 0;
    }
}
