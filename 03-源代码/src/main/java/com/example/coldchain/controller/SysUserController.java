package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.SysUser;
import com.example.coldchain.service.SysRoleService;
import com.example.coldchain.service.SysUserService;
import com.example.coldchain.util.PasswordUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import javax.servlet.http.HttpServletRequest;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/user")
public class SysUserController {

    @Autowired
    private SysUserService sysUserService;

    @Autowired
    private SysRoleService sysRoleService;

    @RequirePermission("system:user:list")
    /** F-05：user/list 分页 + 关键字过滤，返回 {list,total,pageNum,pageSize} */
    @GetMapping("/list")
    public Result<Map<String, Object>> list(@RequestParam(required = false, defaultValue = "1") Integer pageNum,
                                            @RequestParam(required = false, defaultValue = "10") Integer pageSize,
                                            @RequestParam(required = false) String keyword) {
        if (pageNum == null || pageNum < 1) pageNum = 1;
        if (pageSize == null || pageSize < 1 || pageSize > 100) pageSize = 10;
        List<com.example.coldchain.pojo.SysUser> all = sysUserService.listAll();
        // BUG-106：listAll 无 ORDER BY，MySQL 返回顺序不稳定 → 分页会出现跨页重复/漏行。
        // 分页前统一按 id 升序，保证 page1+page2 恰好覆盖全集。
        all.sort(java.util.Comparator.comparing(com.example.coldchain.pojo.SysUser::getId,
                java.util.Comparator.nullsLast(java.util.Comparator.naturalOrder())));
        if (keyword != null && !keyword.trim().isEmpty()) {
            String k = keyword.trim().toLowerCase();
            all = all.stream().filter(u ->
                (u.getUsername() != null && u.getUsername().toLowerCase().contains(k)) ||
                (u.getRealName() != null && u.getRealName().toLowerCase().contains(k))
            ).collect(java.util.stream.Collectors.toList());
        }
        int total = all.size();
        int from = Math.min((pageNum - 1) * pageSize, total);
        int to = Math.min(from + pageSize, total);
        Map<String, Object> data = new java.util.HashMap<>();
        data.put("list", all.subList(from, to));
        data.put("total", total);
        data.put("pageNum", pageNum);
        data.put("pageSize", pageSize);
        return Result.ok(data);
    }

    @RequirePermission("system:manage")
    @GetMapping("/get/{id}")
    public Result<SysUser> get(@PathVariable Long id) {
        return Result.ok(sysUserService.getById(id));
    }

    @RequirePermission("system:manage")
    @PostMapping("/add")
    public Result<Void> add(@RequestBody Map<String, Object> params) {
        String username = (String) params.get("username");
        if (username == null || username.trim().isEmpty()) {
            return Result.fail(400, "用户名不能为空");
        }
        // BUG-45：重名返回 409 而非 DB 异常 500（与 /api/register 对齐）
        if (sysUserService.getByUsername(username.trim()) != null) {
            return Result.fail(409, "用户名已存在");
        }
        // BUG-155：口令强度策略统一落地（与 /api/register 同口径），此前新增用户可设任意弱口令
        String rawPassword = (String) params.get("password");
        if (!PasswordUtil.isValidPassword(rawPassword)) {
            return Result.fail(400, PasswordUtil.getValidationMessage(rawPassword));
        }
        SysUser user = new SysUser();
        user.setUsername(username);
        user.setPassword(rawPassword);
        user.setRealName((String) params.get("realName"));
        user.setPhone((String) params.get("phone"));
        user.setEmail((String) params.get("email"));
        Object roleId = params.get("roleId");
        user.setRoleId(roleId != null ? ((Number) roleId).longValue() : StatusConstants.DEFAULT_ROLE_VIEWER);
        // BUG-93：角色引用校验，避免非法 roleId 撞外键后统一报 500
        if (sysRoleService.getById(user.getRoleId()) == null) {
            return Result.fail(400, "角色不存在：" + user.getRoleId());
        }
        user.setStatus(params.get("status") != null ? ((Number) params.get("status")).intValue() : StatusConstants.DEFAULT_USER_STATUS);

        return sysUserService.add(user) ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("system:manage")
    @PutMapping("/update")
    public Result<Void> update(@RequestBody Map<String, Object> params, HttpServletRequest request) {
        // BUG-112：缺 id 原实现直接 ((Number)params.get("id")).longValue() → NPE 被兜成 400 空 msg
        Object idObj = params.get("id");
        if (!(idObj instanceof Number)) {
            return Result.fail(400, "缺少用户ID（id），无法更新");
        }
        Long targetId = ((Number) idObj).longValue();
        SysUser target = sysUserService.getById(targetId);
        // BUG-134 同口径：目标不存在给出业务语义，而非 update 返回 0 兜成 500「修改失败」
        if (target == null) {
            return Result.fail(400, "用户不存在或已被删除");
        }

        SysUser user = new SysUser();
        user.setId(targetId);
        user.setUsername((String) params.get("username"));
        if (params.get("password") != null && !((String) params.get("password")).isEmpty()) {
            // BUG-155：重置口令同样走强度策略，否则「新增严格、修改宽松」会成为绕过口子
            String rawPassword = (String) params.get("password");
            if (!PasswordUtil.isValidPassword(rawPassword)) {
                return Result.fail(400, PasswordUtil.getValidationMessage(rawPassword));
            }
            user.setPassword(rawPassword);
        }
        user.setRealName((String) params.get("realName"));
        user.setPhone((String) params.get("phone"));
        user.setEmail((String) params.get("email"));
        Object roleId = params.get("roleId");
        user.setRoleId(roleId != null ? ((Number) roleId).longValue() : StatusConstants.DEFAULT_ROLE_VIEWER);
        user.setStatus(params.get("status") != null ? ((Number) params.get("status")).intValue() : StatusConstants.DEFAULT_USER_STATUS);

        // BUG-132：D-R4 危险操作保护（BUG-109 只堵了 delete 入口，update 入口同样能自我销毁）
        Object current = request.getSession().getAttribute("loginUser");
        Long currentId = (current instanceof SysUser) ? ((SysUser) current).getId() : null;
        boolean roleChanged = user.getRoleId() != null && !user.getRoleId().equals(target.getRoleId());
        if (currentId != null && currentId.equals(targetId)) {
            // ① 不可修改自己的角色：降级=自我销毁（系统可能从此无人能进 system:manage），
            //   提权=绕开「用其他账号操作」的职责分离
            if (roleChanged) {
                return Result.fail(400, "不能修改自己的角色，请使用其他管理员账号操作");
            }
            // ② 不可停用自己：与「不可删除自己」同一目标——禁用后下次登录即被拒
            if (user.getStatus() != null && user.getStatus() == 0 && target.getStatus() != null && target.getStatus() != 0) {
                return Result.fail(400, "不能停用当前登录账号，请使用其他管理员账号操作");
            }
        }
        // ③ 最后一个管理员不可降级：唯一 ADMIN 被改到非管理角色后系统失去全部管理员
        boolean wasAdmin = StatusConstants.ROLE_ADMIN_ID == (target.getRoleId() == null ? -1 : target.getRoleId());
        boolean becomesNonAdmin = roleChanged && user.getRoleId() != StatusConstants.ROLE_ADMIN_ID;
        if (wasAdmin && becomesNonAdmin && sysRoleService.countUsersByRoleId(StatusConstants.ROLE_ADMIN_ID) <= 1) {
            return Result.fail(400, "系统至少保留一个管理员账号");
        }

        return sysUserService.update(user) ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
    }

    @RequirePermission("system:manage")
    @DeleteMapping("/delete/{id}")
    public Result<Void> delete(@PathVariable Long id, HttpServletRequest request) {
        // BUG-134：D 类与 BUG-128 口径对齐——删不存在 id 给业务语义，不再 500「删除失败」
        SysUser target = sysUserService.getById(id);
        if (target == null) {
            return Result.fail(400, "用户不存在或已被删除");
        }
        // BUG-109：admin 可删除自己 → 会话内看似正常，重启后无人能登录（自我销毁）
        Object current = request.getSession().getAttribute("loginUser");
        if (current instanceof SysUser && ((SysUser) current).getId() != null
                && ((SysUser) current).getId().equals(id)) {
            return Result.fail(400, "不能删除当前登录账号，请使用其他管理员账号操作");
        }
        // BUG-132：最后一个管理员不可被他人删除
        if (target.getRoleId() != null && target.getRoleId() == StatusConstants.ROLE_ADMIN_ID
                && sysRoleService.countUsersByRoleId(StatusConstants.ROLE_ADMIN_ID) <= 1) {
            return Result.fail(400, "系统至少保留一个管理员账号");
        }
        return sysUserService.delete(id) ? Result.ok("删除成功", null) : Result.fail(500, "删除失败");
    }
}
