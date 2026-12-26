package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.SysRole;
import com.example.coldchain.service.SysRolePermissionService;
import com.example.coldchain.service.SysRoleService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/role")
public class SysRoleController {

    @Autowired
    private SysRoleService sysRoleService;

    @Autowired
    private SysRolePermissionService sysRolePermissionService;

    @RequirePermission("system:role:list")
    @GetMapping("/list")
    public Result<List<SysRole>> list() {
        return Result.ok(sysRoleService.listAll());
    }

    @GetMapping("/{id}")
    public Result<SysRole> getById(@PathVariable Long id) {
        return Result.ok(sysRoleService.getById(id));
    }

    @RequirePermission("system:manage")
    @PostMapping("/add")
    public Result<Void> add(@RequestBody Map<String, Object> params) {
        SysRole role = new SysRole();
        role.setRoleName((String) params.get("roleName"));
        role.setRoleCode((String) params.get("roleCode"));
        role.setRemark((String) params.get("remark"));

        List<Integer> permIds = (List<Integer>) params.get("permissionIds");
        List<Long> longIds = new java.util.ArrayList<>();
        if (permIds != null) {
            for (Integer id : permIds) longIds.add(id.longValue());
        }
        // BUG-110：两步合并进 service 同一事务——授权失败时角色插入一并回滚，
        // 不再产生「角色已建、授权为零」的残留（原实现无事务，409 后角色残留）
        sysRoleService.addWithPermissions(role, longIds);
        return Result.ok("添加成功", null);
    }

    @RequirePermission("system:manage")
    @PutMapping("/update")
    public Result<Void> update(@RequestBody Map<String, Object> params) {
        SysRole role = new SysRole();
        role.setId(((Number) params.get("id")).longValue());
        role.setRoleName((String) params.get("roleName"));
        role.setRoleCode((String) params.get("roleCode"));
        role.setRemark((String) params.get("remark"));
        sysRoleService.update(role);

        Long roleId = role.getId();
        sysRolePermissionService.removeAllPermissions(roleId);

        List<Integer> permIds = (List<Integer>) params.get("permissionIds");
        if (permIds != null && !permIds.isEmpty()) {
            List<Long> longIds = new java.util.ArrayList<>();
            for (Integer id : permIds) longIds.add(id.longValue());
            sysRolePermissionService.batchAssignPermissions(roleId, longIds);
        }

        return Result.ok("修改成功", null);
    }

    @RequirePermission("system:manage")
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        // BUG-133：删除顺序必须「先判存在 → 删角色（含在用校验）→ 成功后才清权限关联」。
        // 原实现先 removeAllPermissions 再 delete：删除被拒（角色在用抛 400）时权限已被清空，
        // 用户失去权限但角色还在——部分执行；且删不存在角色无条件返回「删除成功」（假成功）。
        if (sysRoleService.getById(id) == null) {
            return Result.fail(400, "角色不存在或已被删除");
        }
        // 「该角色已被用户使用，无法删除」以 RuntimeException 上抛 → 全局处理器转 400 业务拒绝，
        // 与 supplier/goods/warehouse 等业务层引用拦截的 400 口径一致（不转 409，409 保留给 DB 外键兜底）
        sysRoleService.delete(id);
        sysRolePermissionService.removeAllPermissions(id);
        return Result.ok("删除成功", null);
    }
}
