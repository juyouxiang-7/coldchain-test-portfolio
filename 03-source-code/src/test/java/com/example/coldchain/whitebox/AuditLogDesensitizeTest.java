package com.example.coldchain.whitebox;

import com.example.coldchain.aspect.AuditLogAspect;
import com.example.coldchain.pojo.SysUser;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Method;
import java.util.*;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 白盒单测 · BUG-74 审计日志敏感字段脱敏
 * 通过反射调私有 digestArgs，验证 password/salt 及嵌套结构均脱敏
 */
@DisplayName("白盒-BUG74 审计脱敏")
class AuditLogDesensitizeTest {

    private String digest(Object... args) throws Exception {
        AuditLogAspect aspect = new AuditLogAspect();
        Method m = AuditLogAspect.class.getDeclaredMethod("digestArgs", Object[].class);
        m.setAccessible(true);
        return (String) m.invoke(aspect, (Object) args);
    }

    @Test
    @DisplayName("Map中的password/salt被脱敏")
    void mapPasswordDesensitized() throws Exception {
        Map<String, Object> body = new HashMap<>();
        body.put("username", "admin");
        body.put("password", "MyP@ssw0rd");
        body.put("salt", "abc123xyz");
        String json = digest(body);
        assertFalse(json.contains("MyP@ssw0rd"), "明文密码不得进入审计");
        assertFalse(json.contains("abc123xyz"), "盐值不得进入审计");
        assertTrue(json.contains("***"), "应出现脱敏标记");
        assertTrue(json.contains("admin"), "非敏感字段保留");
    }

    @Test
    @DisplayName("大小写与下划线变体也脱敏")
    void variantKeysDesensitized() throws Exception {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("old_password", "oldSecret123");
        body.put("newPassword", "newSecret456");
        body.put("API_TOKEN", "tok_abcdef");
        String json = digest(body);
        assertFalse(json.contains("oldSecret123"));
        assertFalse(json.contains("newSecret456"));
        assertFalse(json.contains("tok_abcdef"));
    }

    @Test
    @DisplayName("嵌套Map与List中的敏感字段也脱敏")
    void nestedDesensitized() throws Exception {
        Map<String, Object> inner = new HashMap<>();
        inner.put("password", "nestedPass");
        List<Map<String, Object>> list = Arrays.asList(inner);
        Map<String, Object> body = new HashMap<>();
        body.put("items", list);
        String json = digest(body);
        assertFalse(json.contains("nestedPass"), "嵌套List中的密码也应脱敏");
    }

    @Test
    @DisplayName("POJO中的敏感字段同样脱敏")
    void pojoDesensitized() throws Exception {
        SysUser user = new SysUser();
        user.setUsername("testuser");
        user.setPassword("pojoPass123");
        String json = digest(user);
        // SysUser 有 @JsonIgnore，序列化本身就不含 password；这里双重保险
        assertFalse(json.contains("pojoPass123"));
        assertTrue(json.contains("testuser"));
    }

    @Test
    @DisplayName("普通业务字段不被误脱敏")
    void normalFieldsUntouched() throws Exception {
        Map<String, Object> body = new HashMap<>();
        body.put("goodsName", "金枕头榴莲");
        body.put("price", 88.5);
        body.put("status", 1);
        String json = digest(body);
        assertTrue(json.contains("金枕头榴莲"));
        assertTrue(json.contains("88.5"));
        assertFalse(json.contains("***"), "无敏感字段时不应出现脱敏标记");
    }
}
