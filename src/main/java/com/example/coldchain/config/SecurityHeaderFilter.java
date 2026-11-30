package com.example.coldchain.config;

import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import javax.servlet.FilterChain;
import javax.servlet.ServletException;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.io.IOException;

/**
 * BUG-154：统一补三项安全响应头（防御纵深）。
 *
 * 背景：项目只依赖 spring-security-crypto 做口令哈希，没有引入 starter-security，
 * 因此没有任何默认安全头。实测响应头仅 Vary / Last-Modified / Cache-Control /
 * Content-Type / Date，缺少以下三项：
 * <ul>
 *   <li>X-Content-Type-Options: nosniff —— 阻止浏览器 MIME 嗅探（上传文件被当脚本执行）；</li>
 *   <li>X-Frame-Options: SAMEORIGIN —— 阻止第三方站点 iframe 嵌套（点击劫持）；</li>
 *   <li>Referrer-Policy —— 跨站跳转不泄露带路径的完整 URL。</li>
 * </ul>
 *
 * 实现要点：用 OncePerRequestFilter 而非拦截器，因为静态资源与未匹配路由
 * 也要带头；且在 doFilter 之前写入，响应提交后无法再改头。
 * 优先级设为最高，保证任何异常响应（含 500 兜底）同样带头。
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
public class SecurityHeaderFilter extends OncePerRequestFilter {

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        if (!response.containsHeader("X-Content-Type-Options")) {
            response.setHeader("X-Content-Type-Options", "nosniff");
        }
        if (!response.containsHeader("X-Frame-Options")) {
            response.setHeader("X-Frame-Options", "SAMEORIGIN");
        }
        if (!response.containsHeader("Referrer-Policy")) {
            response.setHeader("Referrer-Policy", "strict-origin-when-cross-origin");
        }
        chain.doFilter(request, response);
    }
}
