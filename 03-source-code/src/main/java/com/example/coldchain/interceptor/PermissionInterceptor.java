package com.example.coldchain.interceptor;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.mapper.SysUserPermissionMapper;
import com.example.coldchain.pojo.SysUser;
import com.example.coldchain.service.SysPermissionService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;
import org.springframework.web.method.HandlerMethod;
import org.springframework.web.servlet.HandlerInterceptor;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;
import java.io.IOException;
import java.util.List;

@Component
public class PermissionInterceptor implements HandlerInterceptor {

    /** 超级管理员角色 ID：统一引用 StatusConstants.ROLE_ADMIN_ID（BUG-132，消除双份魔法数字） */
    private static final long ROLE_ADMIN_ID = com.example.coldchain.common.StatusConstants.ROLE_ADMIN_ID;

    @Autowired
    private SysUserPermissionMapper sysUserPermissionMapper;

    @Autowired
    private SysPermissionService sysPermissionService;

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) throws Exception {
        if (!(handler instanceof HandlerMethod)) {
            return true;
        }

        HandlerMethod handlerMethod = (HandlerMethod) handler;
        RequirePermission annotation = handlerMethod.getMethodAnnotation(RequirePermission.class);

        if (annotation == null) {
            return true;
        }

        String requiredPermission = annotation.value();
        HttpSession session = request.getSession();
        SysUser user = (SysUser) session.getAttribute("loginUser");

        if (user == null) {
            writeJson(response, 401, 401, "未登录，请先登录");
            return false;
        }

        // 超级管理员放行全部标注接口，避免依赖 sys_user_permission 逐条授权
        if (user.getRoleId() != null && user.getRoleId() == ROLE_ADMIN_ID) {
            return true;
        }

        // 用户权限 ∪ 角色权限：支持两种授权方式（sys_user_permission 逐用户 / sys_role_permission 按角色）
        List<String> userPermissions = sysUserPermissionMapper.findPermissionCodesByUserId(user.getId());
        if (userPermissions != null && userPermissions.contains(requiredPermission)) {
            return true;
        }

        List<String> rolePermissions = sysPermissionService.findPermissionCodesByRoleId(user.getRoleId());
        if (rolePermissions != null && rolePermissions.contains(requiredPermission)) {
            return true;
        }

        writeJson(response, 403, 403, "权限不足，该操作需要权限：" + requiredPermission);
        return false;
    }

    /** 统一返回 Result 结构 JSON，替代 sendError（与全局返回体保持一致） */
    private void writeJson(HttpServletResponse response, int httpStatus, int code, String msg) throws IOException {
        response.setStatus(httpStatus);
        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().write("{\"code\":" + code + ",\"msg\":\"" + msg + "\",\"data\":null}");
    }
}
