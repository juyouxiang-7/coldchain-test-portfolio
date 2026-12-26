package com.example.coldchain.whitebox;

import com.example.coldchain.common.Result;
import com.example.coldchain.controller.H5AuthController;
import com.example.coldchain.mapper.SysUserPermissionMapper;
import com.example.coldchain.pojo.Driver;
import com.example.coldchain.pojo.SysUser;
import com.example.coldchain.service.CustomerService;
import com.example.coldchain.service.DriverService;
import com.example.coldchain.service.LoginAttemptService;
import com.example.coldchain.service.SupplierService;
import com.example.coldchain.service.SysPermissionService;
import com.example.coldchain.service.SysUserService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.MockitoAnnotations;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpSession;

import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.*;

/**
 * 白盒单测 · BUG-152 开通账号接口鉴权与防覆盖
 *
 * 三条断言对应缺陷的两条利用路径：
 * ①未登录即可进入业务逻辑（原缺陷）→ 现必须 401，且不得触达任何 Service（不查库）；
 * ②非管理员可调用 → 403；
 * ③传已存在的 refId 覆盖口令接管账号 → 409，且不得调用 update。
 */
@DisplayName("白盒-BUG152 开通账号鉴权")
class H5AccountOpenAuthTest {

    @Mock private CustomerService customerService;
    @Mock private DriverService driverService;
    @Mock private SupplierService supplierService;
    @Mock private SysUserService sysUserService;
    @Mock private LoginAttemptService loginAttemptService;
    @Mock private SysUserPermissionMapper sysUserPermissionMapper;
    @Mock private SysPermissionService sysPermissionService;

    @InjectMocks private H5AuthController controller;

    @BeforeEach
    void setUp() {
        MockitoAnnotations.openMocks(this);
    }

    private Map<String, Object> body(String role, Object refId, String username, String password) {
        Map<String, Object> m = new HashMap<>();
        m.put("roleType", role);
        m.put("refId", refId);
        m.put("username", username);
        m.put("password", password);
        return m;
    }

    private MockHttpServletRequest req(MockHttpSession session) {
        MockHttpServletRequest r = new MockHttpServletRequest();
        if (session != null) {
            r.setSession(session);
        }
        return r;
    }

    private SysUser user(long id, long roleId) {
        SysUser u = new SysUser();
        u.setId(id);
        u.setUsername("op" + id);
        u.setRoleId(roleId);
        return u;
    }

    @Test
    @DisplayName("未登录：返回 401，且不进入业务逻辑（不查库、不写库）")
    void anonymousRejected() {
        Result<Map<String, Object>> r = controller.register(
                body("driver", 1L, "hacker", "123456"), req(null));

        assertEquals(401, r.getCode(), "未登录必须是 401");
        assertTrue(r.getMsg().contains("未登录"), "文案应指向未登录：" + r.getMsg());
        verifyNoInteractions(driverService, customerService, supplierService);
    }

    @Test
    @DisplayName("已登录但无 system:manage：返回 403，且不写库")
    void nonManagerRejected() {
        MockHttpSession s = new MockHttpSession();
        s.setAttribute("loginUser", user(7L, 3L)); // 普通查看员
        when(sysUserPermissionMapper.findPermissionCodesByUserId(7L)).thenReturn(Collections.emptyList());
        when(sysPermissionService.findPermissionCodesByRoleId(3L)).thenReturn(Collections.singletonList("biz:read"));

        Result<Map<String, Object>> r = controller.register(
                body("driver", 1L, "opened", "Abc@12345"), req(s));

        assertEquals(403, r.getCode(), "无权限必须 403");
        assertTrue(r.getMsg().contains("system:manage"), "文案应指明所需权限：" + r.getMsg());
        verify(driverService, never()).update(any(Driver.class));
    }

    @Test
    @DisplayName("管理员开通未开通司机：成功，口令以 BCrypt 落库")
    void adminOpensFreshDriver() {
        MockHttpSession s = new MockHttpSession();
        s.setAttribute("loginUser", user(1L, 1L)); // admin

        Driver d = new Driver();
        d.setId(5L);
        d.setDriverName("张德胜");
        when(driverService.getById(5L)).thenReturn(d);
        when(driverService.getByUsername("driver_new")).thenReturn(null);

        Result<Map<String, Object>> r = controller.register(
                body("driver", 5L, "driver_new", "Abc@12345"), req(s));

        assertEquals(200, r.getCode(), "管理员开通应成功：" + r.getMsg());
        verify(driverService).update(argThat(upd -> upd.getId() == 5L
                && "driver_new".equals(upd.getUsername())
                && upd.getPassword() != null && upd.getPassword().startsWith("$2")
                && !"Abc@12345".equals(upd.getPassword())
                && upd.getAccountStatus() == 1));
    }

    @Test
    @DisplayName("已开通司机不可被覆盖：409，且不调用 update（原账号接管路径）")
    void existingDriverNotOverwritten() {
        MockHttpSession s = new MockHttpSession();
        s.setAttribute("loginUser", user(1L, 1L));

        Driver d = new Driver();
        d.setId(5L);
        d.setUsername("driver1"); // 已开通
        when(driverService.getById(5L)).thenReturn(d);

        Result<Map<String, Object>> r = controller.register(
                body("driver", 5L, "attacker", "123456"), req(s));

        assertEquals(409, r.getCode(), "已开通账号必须拒绝覆盖");
        assertTrue(r.getMsg().contains("driver1"), "文案应指出已开通账号：" + r.getMsg());
        verify(driverService, never()).update(any(Driver.class));
    }

    @Test
    @DisplayName("用户级授予 system:manage：允许开通（与权限拦截器并集口径一致）")
    void userLevelPermissionAllowed() {
        MockHttpSession s = new MockHttpSession();
        s.setAttribute("loginUser", user(9L, 4L)); // 非 admin 角色，但单独授权
        when(sysUserPermissionMapper.findPermissionCodesByUserId(9L))
                .thenReturn(Collections.singletonList("system:manage"));

        Driver d = new Driver();
        d.setId(6L);
        when(driverService.getById(6L)).thenReturn(d);
        when(driverService.getByUsername("driver_x")).thenReturn(null);

        Result<Map<String, Object>> r = controller.register(
                body("driver", 6L, "driver_x", "Abc@12345"), req(s));

        assertEquals(200, r.getCode(), "用户级授权应放行：" + r.getMsg());
        verify(driverService).update(any(Driver.class));
    }

    @Test
    @DisplayName("H5 通关专员会话（loginStaff）不算管理端：401")
    void h5StaffIsNotManager() {
        MockHttpSession s = new MockHttpSession();
        s.setAttribute("loginStaff", 1L);
        s.setAttribute("h5Role", "customs");

        Result<Map<String, Object>> r = controller.register(
                body("supplier", 3L, "sup_x", "Abc@12345"), req(s));

        assertEquals(401, r.getCode(), "H5 会话不得开通账号");
        verifyNoInteractions(supplierService);
    }

    @Test
    @DisplayName("refId 缺省时管理员请求返回 400（入参校验仍在鉴权之后）")
    void missingRefIdAfterAuth() {
        MockHttpSession s = new MockHttpSession();
        s.setAttribute("loginUser", user(1L, 1L));

        Result<Map<String, Object>> r = controller.register(
                body("driver", null, "nodriver", "Abc@12345"), req(s));

        assertEquals(400, r.getCode());
        verify(driverService, never()).getById(anyLong());
    }
}
