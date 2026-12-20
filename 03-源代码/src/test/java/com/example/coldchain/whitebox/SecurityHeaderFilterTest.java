package com.example.coldchain.whitebox;

import com.example.coldchain.config.SecurityHeaderFilter;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

/**
 * BUG-54 收口护栏：接口响应必须带 no-store，静态资源交给 WebConfig 的 no-cache。
 * 若有人删掉 SecurityHeaderFilter 里的缓存头分支，这两个用例直接红。
 */
class SecurityHeaderFilterTest {

    private final SecurityHeaderFilter filter = new SecurityHeaderFilter();

    private MockHttpServletResponse run(String uri) throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest("GET", uri);
        MockHttpServletResponse response = new MockHttpServletResponse();
        filter.doFilter(request, response, (req, resp) -> {
        });
        return response;
    }

    @Test
    void apiResponseGetsNoStoreAndSecurityHeaders() throws Exception {
        // 列表接口：浏览器不得缓存 JSON（否则改数据后列表读旧值）；401/500 同样走这里
        for (String uri : new String[]{"/user/list", "/task/list", "/supplier/list", "/stat/all"}) {
            MockHttpServletResponse resp = run(uri);
            assertEquals("no-store", resp.getHeader("Cache-Control"), uri);
            assertEquals("no-cache", resp.getHeader("Pragma"), uri);
            assertEquals("nosniff", resp.getHeader("X-Content-Type-Options"), uri);
            assertEquals("SAMEORIGIN", resp.getHeader("X-Frame-Options"), uri);
            assertEquals("strict-origin-when-cross-origin", resp.getHeader("Referrer-Policy"), uri);
        }
    }

    @Test
    void staticAssetDoesNotGetNoStore() throws Exception {
        // 页面/静态资源由 WebConfig 的 CacheControl.noCache() 负责（304 协商），过滤器不写 Cache-Control
        for (String uri : new String[]{"/user.html", "/css/app.css", "/js/app.js", "/img/logo.png"}) {
            MockHttpServletResponse resp = run(uri);
            assertNull(resp.getHeader("Cache-Control"), uri);
            assertNull(resp.getHeader("Pragma"), uri);
            // 安全头不分静态/动态，一律要有
            assertEquals("nosniff", resp.getHeader("X-Content-Type-Options"), uri);
        }
    }
}
