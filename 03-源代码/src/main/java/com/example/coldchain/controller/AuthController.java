package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.mapper.SysUserPermissionMapper;
import com.example.coldchain.pojo.SysUser;
import com.example.coldchain.service.SysPermissionService;
import com.example.coldchain.service.SysUserService;
import com.example.coldchain.util.PasswordUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class AuthController {

    @Autowired
    private SysUserService sysUserService;

    @Autowired
    private SysUserPermissionMapper sysUserPermissionMapper;

    @Autowired
    private SysPermissionService sysPermissionService;

    @Autowired
    private com.example.coldchain.service.LoginAttemptService loginAttemptService;

    @PostMapping("/login")
    public Result<SysUser> login(@RequestBody Map<String, String> params, HttpServletRequest request) {
        String username = params.get("username");
        String password = params.get("password");

        if (username == null || password == null) {
            return Result.fail(400, "用户名和密码不能为空");
        }

        // F-07：锁粒度 = 凭证域。sys_user 账户体系共用一把锁（B 端与 H5 通关分支同域）
        String lockKey = "sys:" + username;

        // F-07：锁定期间正确密码也被拒（安全语义）
        int locked = loginAttemptService.lockedSeconds(lockKey);
        if (locked > 0) {
            return Result.fail(423, "账号已锁定，请在 " + Math.ceil(locked / 60.0) + " 分钟后重试");
        }

        SysUser user = sysUserService.login(username, password);

        if (user != null) {
            loginAttemptService.clear(lockKey); // 登录成功清零计数
            HttpSession session = request.getSession();
            // BUG-153：认证通过后轮换会话 ID，防会话固定（攻击者预置 JSESSIONID 复用登录态）。
            // getSession() 已保证会话存在，changeSessionId 不会抛 IllegalStateException。
            request.changeSessionId();
            session.setAttribute("loginUser", user);
            return Result.ok("登录成功", user);
        }
        loginAttemptService.recordFailure(lockKey); // F-07：失败计数
        return Result.fail(401, "用户名或密码错误");
    }

    /**
     * 当前登录用户 + 权限码列表（前端据此隐藏导航/禁用写按钮）。
     * 权限口径与 PermissionInterceptor 一致：admin(roleId=1) 全量放行；
     * 其他用户取 用户权限 ∪ 角色权限。
     */
    @GetMapping("/me")
    public Result<Map<String, Object>> me(HttpServletRequest request) {
        SysUser user = (SysUser) request.getSession().getAttribute("loginUser");
        if (user == null) {
            return Result.fail(401, "未登录，请先登录");
        }
        List<String> perms = new ArrayList<>();
        if (user.getRoleId() != null && user.getRoleId() == 1L) {
            perms.add("system:manage");
            perms.add("biz:write");
            perms.add("system:user:list");
            perms.add("system:role:list");
        } else {
            List<String> up = sysUserPermissionMapper.findPermissionCodesByUserId(user.getId());
            List<String> rp = sysPermissionService.findPermissionCodesByRoleId(user.getRoleId());
            if (up != null) {
                perms.addAll(up);
            }
            if (rp != null) {
                perms.addAll(rp);
            }
        }
        Map<String, Object> data = new HashMap<>();
        data.put("user", user);
        data.put("permissions", perms);
        return Result.ok("ok", data);
    }

    @PostMapping("/register")
    public Result<Void> register(@RequestBody Map<String, String> params) {
        String username = params.get("username");
        String password = params.get("password");
        String realName = params.get("realName");

        if (username == null || password == null || realName == null) {
            return Result.fail(400, "用户名、密码和姓名不能为空");
        }

        // BUG-155：原实现只判 length<6，6 位纯数字即可注册。PasswordUtil.isValidPassword
        // 早就有完整策略（8 位 + 大小写 + 数字 + 特殊字符），但全项目无调用点，属策略未落地。
        // 此处与 /user/add 统一接入，失败按具体缺失项返回提示。
        if (!PasswordUtil.isValidPassword(password)) {
            return Result.fail(400, PasswordUtil.getValidationMessage(password));
        }

        // 检查用户名是否已存在
        SysUser existUser = sysUserService.getByUsername(username);
        if (existUser != null) {
            return Result.fail(409, "用户名已存在");
        }

        SysUser user = new SysUser();
        user.setUsername(username);
        user.setPassword(password);
        user.setRealName(realName);
        user.setStatus(1);
        user.setRoleId(3L); // 默认只读查看员

        return sysUserService.add(user) ? Result.ok("注册成功", null) : Result.fail(500, "注册失败");
    }

    /** 退出登录：销毁 Session，防止"假登出"后会话仍可用 */
    @PostMapping("/logout")
    public Result<Void> logout(HttpServletRequest request) {
        HttpSession session = request.getSession(false);
        if (session != null) {
            session.invalidate();
        }
        return Result.ok("退出成功", null);
    }
}
