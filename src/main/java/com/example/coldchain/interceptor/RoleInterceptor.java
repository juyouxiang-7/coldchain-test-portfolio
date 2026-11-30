package com.example.coldchain.interceptor;

import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;

/**
 * H5 角色拦截器：按路径前缀校验对应角色的登录态与身份匹配
 * /m/driver/**  → session.loginDriver
 * /m/supplier/** → session.loginSupplier
 * /m/warehouse/** → session.loginStaff（仓库看板，内部员工）
 * 客户接口仍走 /c/** + CustomerInterceptor，互不越界
 */
@Component
public class RoleInterceptor implements HandlerInterceptor {

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) throws Exception {
        String uri = request.getRequestURI();
        HttpSession session = request.getSession();

        String requiredAttr;
        if (uri.startsWith("/m/driver/")) {
            requiredAttr = "loginDriver";
        } else if (uri.startsWith("/m/supplier/")) {
            requiredAttr = "loginSupplier";
        } else if (uri.startsWith("/m/customs/")) {
            requiredAttr = "loginStaff"; // 通关专员：内部员工 sys_user 账号
        } else if (uri.startsWith("/m/warehouse/")) {
            // BUG-151：原 /m/** 整体免登录放行，仓库看板接口会返回车牌、司机姓名、
            // 货物与路线，属未授权读取在途运输数据。仓库岗属内部员工，复用 loginStaff。
            requiredAttr = "loginStaff";
        } else {
            return true; // 其他 /m/** 路径不由本拦截器管
        }

        Object v = session.getAttribute(requiredAttr);
        if (v != null) {
            return true;
        }

        // BUG-108：区分「已登录但角色不符」与「完全未登录」。
        // 原实现一律 401，而静态页 api.js 见 401 就跳登录页 ——
        // 已登录用户点错角色入口会被静默登出，且审计上无法区分未认证访问与越权尝试。
        // 口径：H5 轨内任一身份存在 = 已认证 → 403；一条 H5 身份都没有 → 401（引导去 H5 登录页）。
        // 注：B 端 loginUser 不计入本判断，B 端与 H5 是双轨隔离，B 端会话访问 H5 接口仍应回 H5 登录页。
        boolean h5LoggedIn = session.getAttribute("loginDriver") != null
                || session.getAttribute("loginSupplier") != null
                || session.getAttribute("loginStaff") != null
                || session.getAttribute("loginCustomer") != null;

        response.setContentType("application/json;charset=UTF-8");
        if (h5LoggedIn) {
            response.setStatus(403);
            response.getWriter().write(
                    "{\"code\":403,\"msg\":\"当前角色无权访问该接口，请使用对应角色账号\",\"data\":null}");
        } else {
            response.setStatus(401);
            response.getWriter().write("{\"code\":401,\"msg\":\"未登录，请先登录\",\"data\":null}");
        }
        return false;
    }
}
