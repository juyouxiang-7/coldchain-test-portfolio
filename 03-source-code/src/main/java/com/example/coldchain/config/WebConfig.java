package com.example.coldchain.config;

import com.example.coldchain.interceptor.CustomerInterceptor;
import com.example.coldchain.interceptor.LoginInterceptor;
import com.example.coldchain.interceptor.PermissionInterceptor;
import com.example.coldchain.interceptor.RoleInterceptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.CacheControl;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@Configuration
public class WebConfig implements WebMvcConfigurer {

    @Autowired
    private LoginInterceptor loginInterceptor;

    @Autowired
    private PermissionInterceptor permissionInterceptor;

    @Autowired
    private CustomerInterceptor customerInterceptor;

    @Autowired
    private RoleInterceptor roleInterceptor;

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        // ========== 登录拦截器：拦截所有接口，放行页面和静态资源 ==========
        registry.addInterceptor(loginInterceptor)
                .addPathPatterns("/**")
                .excludePathPatterns(
                        "/api/login",
                        "/api/register",
                        "/api/logout",
                        "/auth/login",
                        "/auth/register",
                        "/user/login",
                        "/user/register",
                        "/c/**",
                        "/m/**",
                        "/error",
                        "/**/*.html",
                        "/**/*.js",
                        "/**/*.css",
                        "/**/*.png",
                        "/**/*.jpg",
                        "/**/*.ico",
                        "/**/*.svg"
                );

        // ========== 权限拦截器：只拦截业务接口 ==========
        registry.addInterceptor(permissionInterceptor)
                .addPathPatterns("/**")
                .excludePathPatterns(
                        "/api/login",
                        "/api/register",
                        "/api/logout",
                        "/auth/login",
                        "/auth/register",
                        "/user/login",
                        "/user/register",
                        "/c/**",
                        "/m/**",
                        "/error",
                        "/**/*.html",
                        "/**/*.js",
                        "/**/*.css",
                        "/**/*.png",
                        "/**/*.jpg",
                        "/**/*.ico",
                        "/**/*.svg"
                );

        // ========== C 端客户鉴权：只拦 /c/**，登录/注册/商品浏览放行 ==========
        registry.addInterceptor(customerInterceptor)
                .addPathPatterns("/c/**")
                .excludePathPatterns(
                        "/c/login",
                        "/c/register",
                        "/c/goods/list",
                        "/error"
                );

        // ========== H5 角色鉴权：司机/供应商/通关专员/仓库看板分别校验对应身份 ==========
        // BUG-151：warehouse 原未纳入，导致 /m/warehouse/board 免登录可读在途数据
        registry.addInterceptor(roleInterceptor)
                .addPathPatterns("/m/driver/**", "/m/supplier/**", "/m/customs/**", "/m/warehouse/**")
                .excludePathPatterns("/error");
    }

    /**
     * BUG-54/60 系列治本：静态页面与资源禁用浏览器缓存。
     * 此前 HTML 零缓存控制头 → 浏览器启发式缓存旧页面，前端修复后用户
     * 看到的仍是旧代码（手测「修复没生效」的根因）。no-cache = 每次协商验证，
     * 未变更时走 304 不重传内容，不影响性能。
     */
    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
        registry.addResourceHandler("/**")
                .addResourceLocations("classpath:/static/")
                .setCacheControl(CacheControl.noCache());
    }
}
