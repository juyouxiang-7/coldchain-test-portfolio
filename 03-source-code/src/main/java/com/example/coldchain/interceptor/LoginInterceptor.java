package com.example.coldchain.interceptor;

import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;

@Component
public class LoginInterceptor implements HandlerInterceptor {

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) throws Exception {
        HttpSession session = request.getSession();
        Object user = session.getAttribute("loginUser");

        if (user != null) {
            return true;
        }

        // 判断是否为 API 请求（路径包含 /list /add /update /delete 等）
        String uri = request.getRequestURI();
        boolean isApiRequest = uri.startsWith("/api/me")
                || uri.startsWith("/driver/") || uri.startsWith("/vehicle/")
                || uri.startsWith("/task/") || uri.startsWith("/route/")
                || uri.startsWith("/supplier/") || uri.startsWith("/goods/")
                || uri.startsWith("/warehouse/") || uri.startsWith("/purchase/")
                || uri.startsWith("/temperature/") || uri.startsWith("/customs/")
                || uri.startsWith("/user/") || uri.startsWith("/role/")
                || uri.startsWith("/stat/") || uri.startsWith("/logisticsNode/")
                || uri.startsWith("/item/") || uri.startsWith("/permission/")
                || uri.startsWith("/exception/") || uri.startsWith("/monitor/")
                || uri.startsWith("/trace/");

        if (isApiRequest || "XMLHttpRequest".equals(request.getHeader("X-Requested-With"))) {
            response.setStatus(401);
            response.setContentType("application/json;charset=UTF-8");
            // 统一返回 Result 结构，与全局返回体一致（原为 success/message 旧结构）
            response.getWriter().write("{\"code\":401,\"msg\":\"未登录，请先登录\",\"data\":null}");
        } else {
            response.sendRedirect("/login.html");
        }

        return false;
    }
}