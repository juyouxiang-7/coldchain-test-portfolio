package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.mapper.SysUserPermissionMapper;
import com.example.coldchain.pojo.Customer;
import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.Supplier;
import com.example.coldchain.pojo.SysUser;
import com.example.coldchain.service.CustomerService;
import com.example.coldchain.service.DriverService;
import com.example.coldchain.service.SupplierService;
import com.example.coldchain.service.SysPermissionService;
import com.example.coldchain.util.PasswordUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * H5 多角色统一认证（Phase 0）
 * 角色：customer(客户/customer表) driver(司机/driver表) supplier(供应商/supplier表)
 * session 约定：h5Role=角色标识，loginCustomer/loginDriver/loginSupplier=对应实体ID
 * 通关专员 H5 复用 B端 admin 账号（Phase 3 时接入 sys_user 校验）
 */
@RestController
@RequestMapping("/m/auth")
public class H5AuthController {

    @Autowired
    private CustomerService customerService;

    @Autowired
    private DriverService driverService;

    @Autowired
    private SupplierService supplierService;

    @Autowired
    private com.example.coldchain.service.SysUserService sysUserService;

    @Autowired
    private com.example.coldchain.service.LoginAttemptService loginAttemptService;

    @Autowired
    private SysUserPermissionMapper sysUserPermissionMapper;

    @Autowired
    private SysPermissionService sysPermissionService;

    /** 开通 H5 账号所需权限码：管理端账号维护权限 */
    private static final String PERM_ACCOUNT_OPEN = "system:manage";

    @PostMapping("/login")
    public Result<Map<String, Object>> login(@RequestBody Map<String, Object> body, HttpServletRequest request) {
        HttpSession session = request.getSession();
        String roleType = (String) body.get("roleType");
        String username = (String) body.get("username");
        String password = (String) body.get("password");

        if (roleType == null || username == null || username.trim().isEmpty() || password == null || password.isEmpty()) {
            return Result.fail(400, "角色、用户名、密码不能为空");
        }
        username = username.trim();

        // F-07：锁粒度 = 凭证域（sys / driver / supplier / customer）。
        // customs 复用 sys_user 账户体系，必须与 B 端共用 sys: 锁，否则可绕过 B 端锁定计数。
        String realm = "customs".equals(roleType) ? "sys" : roleType;
        String lockKey = realm + ":" + username;
        int locked = loginAttemptService.lockedSeconds(lockKey);
        if (locked > 0) {
            return Result.fail(423, "账号已锁定，请在 " + Math.ceil(locked / 60.0) + " 分钟后重试");
        }

        Long userId;
        String displayName;
        switch (roleType) {
            case "customer": {
                Customer c = customerService.getByUsername(username);
                if (c == null || !PasswordUtil.matches(password, c.getPassword())) {
                    loginAttemptService.recordFailure(lockKey);
                    return Result.fail(400, "用户名或密码错误");
                }
                if (c.getStatus() == null || c.getStatus() != 1) {
                    return Result.fail(403, "账号已被禁用");
                }
                userId = c.getId();
                displayName = c.getNickname() != null ? c.getNickname() : c.getUsername();
                clearH5Roles(session);
                session.setAttribute("loginCustomer", c.getId());
                break;
            }
            case "driver": {
                Driver d = driverService.getByUsername(username);
                if (d == null || d.getPassword() == null || !PasswordUtil.matches(password, d.getPassword())) {
                    loginAttemptService.recordFailure(lockKey);
                    return Result.fail(400, "用户名或密码错误");
                }
                if (d.getAccountStatus() == null || d.getAccountStatus() != 1) {
                    return Result.fail(403, "司机账号未开通或已禁用");
                }
                userId = d.getId();
                displayName = d.getDriverName();
                clearH5Roles(session);
                session.setAttribute("loginDriver", d.getId());
                break;
            }
            case "supplier": {
                Supplier s = supplierService.getByUsername(username);
                if (s == null || s.getPassword() == null || !PasswordUtil.matches(password, s.getPassword())) {
                    loginAttemptService.recordFailure(lockKey);
                    return Result.fail(400, "用户名或密码错误");
                }
                if (s.getStatus() == null || s.getStatus() != 1) {
                    return Result.fail(403, "供应商账号已被禁用");
                }
                userId = s.getId();
                displayName = s.getSupplierName();
                clearH5Roles(session);
                session.setAttribute("loginSupplier", s.getId());
                break;
            }
            case "customs": {
                // 通关专员为内部员工，复用 B 端 sys_user 账号体系
                com.example.coldchain.pojo.SysUser u = sysUserService.login(username, password);
                if (u == null) {
                    loginAttemptService.recordFailure(lockKey);
                    return Result.fail(400, "用户名或密码错误");
                }
                userId = u.getId();
                displayName = u.getRealName() != null ? u.getRealName() : u.getUsername();
                clearH5Roles(session);
                session.setAttribute("loginStaff", u.getId());
                break;
            }
            default:
                return Result.fail(400, "不支持的角色类型：" + roleType);
        }

        loginAttemptService.clear(lockKey); // F-07：登录成功清零计数
        // BUG-153：认证通过后轮换会话 ID，防会话固定。须在写登录属性前执行，
        // 使攻击者事先持有的 JSESSIONID 作废；session 对象本身不变，后续 setAttribute 仍有效。
        request.changeSessionId();
        session.setAttribute("h5Role", roleType);
        Map<String, Object> data = new HashMap<>();
        data.put("role", roleType);
        data.put("userId", userId);
        data.put("name", displayName);
        return Result.ok("登录成功", data);
    }

    @PostMapping("/logout")
    public Result<Void> logout(HttpSession session) {
        clearH5Roles(session);
        return Result.ok("已退出登录", null);
    }

    /** 切换 H5 角色/重新登录时清空全部旧身份属性，防止旧角色权限残留 */
    private void clearH5Roles(HttpSession session) {
        session.removeAttribute("loginCustomer");
        session.removeAttribute("loginDriver");
        session.removeAttribute("loginSupplier");
        session.removeAttribute("loginStaff");
        session.removeAttribute("h5Role");
    }

    /** 当前登录身份（供 H5 页面初始化用） */
    @GetMapping("/me")
    public Result<Map<String, Object>> me(HttpServletRequest request) {
        HttpSession session = request.getSession();
        String role = (String) session.getAttribute("h5Role");
        if (role == null) {
            return Result.fail(401, "未登录，请先登录");
        }
        Map<String, Object> data = new HashMap<>();
        data.put("role", role);
        switch (role) {
            case "customer": {
                Object v = session.getAttribute("loginCustomer");
                Customer c = v instanceof Long ? customerService.getById((Long) v) : null;
                if (c == null) return Result.fail(401, "登录已失效");
                data.put("userId", c.getId());
                data.put("name", c.getNickname() != null ? c.getNickname() : c.getUsername());
                break;
            }
            case "driver": {
                Object v = session.getAttribute("loginDriver");
                Driver d = v instanceof Long ? driverService.getById((Long) v) : null;
                if (d == null) return Result.fail(401, "登录已失效");
                data.put("userId", d.getId());
                data.put("name", d.getDriverName());
                break;
            }
            case "supplier": {
                Object v = session.getAttribute("loginSupplier");
                Supplier s = v instanceof Long ? supplierService.getById((Long) v) : null;
                if (s == null) return Result.fail(401, "登录已失效");
                data.put("userId", s.getId());
                data.put("name", s.getSupplierName());
                break;
            }
            case "customs": {
                // 通关专员 H5：me 视角
                Object sv = session.getAttribute("loginStaff");
                com.example.coldchain.pojo.SysUser u = sv instanceof Long ? sysUserService.getById((Long) sv) : null;
                if (u == null) return Result.fail(401, "登录已失效");
                data.put("userId", u.getId());
                data.put("name", u.getRealName() != null ? u.getRealName() : u.getUsername());
                break;
            }
            default:
                return Result.fail(401, "登录已失效");
        }
        return Result.ok(data);
    }

    /**
     * 开通司机/供应商 H5 账号（绑定到已有业务实体）
     *
     * BUG-152 修复（账号接管 P0）：开通是管理端动作，不再是公开自助接口。
     * ①鉴权：必须是 B 端已登录的管理员（loginUser 且具备 system:manage）；WebConfig 把 /m/**
     *   整体放行，故校验只能落在方法内，且必须先于任何入参校验与查库 —— 否则未登录者能通过
     *   错误文案（「司机不存在」）探测实体是否存在；
     * ②防覆盖：已开通的司机会员（username 非空）一律拒绝，避免「传一个已存在的 refId +
     *   自己的口令」把别人的账号改成自己的（原缺陷的利用路径）。口令重置走管理端重置流程。
     */
    @PostMapping("/register")
    public Result<Map<String, Object>> register(@RequestBody Map<String, Object> body, HttpServletRequest request) {
        // ① 鉴权前置
        HttpSession session = request.getSession(false);
        SysUser operator = session == null ? null : currentAccountOpener(session);
        if (operator == null) {
            boolean loggedIn = session != null && session.getAttribute("loginUser") instanceof SysUser;
            return loggedIn
                    ? Result.fail(403, "当前账号无开通权限（需要 " + PERM_ACCOUNT_OPEN + "）")
                    : Result.fail(401, "未登录管理端，无法开通账号");
        }

        String roleType = (String) body.get("roleType");
        String username = (String) body.get("username");
        String password = (String) body.get("password");
        // BUG-160：原写法 `cond ? ((Number)x).longValue() : toLong(x)` 因三元运算符数值提升，
        // 整表达式被定为 long，toLong 返回 null 时自动拆箱 NPE → refId 缺省变 500。改为显式赋值。
        Long refId;
        Object refRaw = body.get("refId");
        if (refRaw instanceof Number) {
            refId = ((Number) refRaw).longValue();
        } else {
            refId = toLong(refRaw);
        }

        if (roleType == null || username == null || username.trim().isEmpty() || password == null || password.isEmpty()) {
            return Result.fail(400, "角色、用户名、密码不能为空");
        }
        username = username.trim();
        if (username.length() < 3 || username.length() > 20) {
            return Result.fail(400, "用户名长度需在3-20位之间");
        }
        if (password.length() < 6 || password.length() > 20) {
            return Result.fail(400, "密码长度需在6-20位之间");
        }
        if (refId == null) {
            return Result.fail(400, "缺少业务实体ID（司机ID/供应商ID）");
        }
        // 用户名全局唯一：跨三张表校验
        if (customerService.getByUsername(username) != null
                || driverService.getByUsername(username) != null
                || supplierService.getByUsername(username) != null) {
            return Result.fail(400, "用户名已存在");
        }

        String encoded = PasswordUtil.encode(password);
        switch (roleType) {
            case "driver": {
                Driver d = driverService.getById(refId);
                if (d == null) return Result.fail(404, "司机不存在");
                // ② 已开通不覆盖：原缺陷正是靠覆盖 password/accountStatus 接管账号
                if (d.getUsername() != null && !d.getUsername().trim().isEmpty()) {
                    return Result.fail(409, "该司机已开通账号（" + d.getUsername() + "），如需重置口令请走管理端重置");
                }
                Driver upd = new Driver();
                upd.setId(refId);
                upd.setUsername(username);
                upd.setPassword(encoded);
                upd.setAccountStatus(1);
                driverService.update(upd);
                break;
            }
            case "supplier": {
                Supplier s = supplierService.getById(refId);
                if (s == null) return Result.fail(404, "供应商不存在");
                if (s.getUsername() != null && !s.getUsername().trim().isEmpty()) {
                    return Result.fail(409, "该供应商已开通账号（" + s.getUsername() + "），如需重置口令请走管理端重置");
                }
                supplierService.openAccount(refId, username, encoded);
                break;
            }
            default:
                return Result.fail(400, "该角色不支持自助开通（客户走 /c/register）");
        }

        Map<String, Object> data = new HashMap<>();
        data.put("role", roleType);
        data.put("username", username);
        data.put("operator", operator.getUsername());
        return Result.ok("账号开通成功", data);
    }

    /**
     * 判定当前会话是否为「可开通账号的管理端操作者」。
     * 口径与 PermissionInterceptor 一致：admin(roleId=1) 全量放行，其余取 用户权限 ∪ 角色权限。
     * 注意只认 B 端 loginUser —— H5 通关专员（loginStaff）不在此列。
     */
    private SysUser currentAccountOpener(HttpSession session) {
        Object v = session.getAttribute("loginUser");
        if (!(v instanceof SysUser)) {
            return null;
        }
        SysUser user = (SysUser) v;
        if (user.getRoleId() != null && user.getRoleId() == StatusConstants.ROLE_ADMIN_ID) {
            return user;
        }
        List<String> userPerms = sysUserPermissionMapper.findPermissionCodesByUserId(user.getId());
        if (userPerms != null && userPerms.contains(PERM_ACCOUNT_OPEN)) {
            return user;
        }
        List<String> rolePerms = user.getRoleId() == null ? null
                : sysPermissionService.findPermissionCodesByRoleId(user.getRoleId());
        if (rolePerms != null && rolePerms.contains(PERM_ACCOUNT_OPEN)) {
            return user;
        }
        return null;
    }

    private Long toLong(Object v) {
        if (v == null) return null;
        if (v instanceof Number) return ((Number) v).longValue();
        try {
            return Long.parseLong(v.toString().trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
