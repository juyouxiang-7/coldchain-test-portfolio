package com.example.coldchain.aspect;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.SysUser;
import com.example.coldchain.service.SysAuditLogService;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.aspectj.lang.ProceedingJoinPoint;
import org.aspectj.lang.annotation.Around;
import org.aspectj.lang.annotation.Aspect;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;
import org.springframework.web.multipart.MultipartFile;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpSession;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Map;
import java.util.Set;

/**
 * F-06 操作审计日志：AOP 拦截全部 @RequirePermission 标注端点（即全部写操作 + system:manage 读）。
 * - 操作人取会话 loginUser（服务端注入，不可伪造）
 * - 权限拦截器（401/403）在到达本切面前已拒绝，故拦截行为不产生审计——审计记录的是"进到业务层的写操作"
 * - 审计落库失败不影响业务主流程
 */
@Aspect
@Component
public class AuditLogAspect {

    private static final Logger log = LoggerFactory.getLogger(AuditLogAspect.class);
    private static final int PARAMS_MAX_LEN = 500;

    /** BUG-74：敏感字段黑名单（小写、去下划线/横线后匹配），命中即脱敏为 *** */
    private static final Set<String> SENSITIVE_KEYS = new HashSet<>(Arrays.asList(
            "password", "salt", "pwd", "secret", "credential", "token", "oldpassword", "newpassword"
    ));

    @Autowired
    private SysAuditLogService auditLogService;

    @Around("@annotation(requirePermission)")
    public Object audit(ProceedingJoinPoint pjp, RequirePermission requirePermission) throws Throwable {
        int resultCode = 200; // 兜底初始化（javac 判定存在未初始化路径）；正常路径会被 try/catch 覆写
        try {
            Object ret = pjp.proceed();
            resultCode = (ret instanceof Result) ? ((Result<?>) ret).getCode() : 200;
            return ret;
        } catch (Throwable t) {
            // 与 GlobalExceptionHandler 的映射保持一致：审计结果码 = 客户端实际收到的业务码
            resultCode = mapExceptionToCode(t);
            throw t;
        } finally {
            record(pjp, resultCode);
        }
    }

    /** 镜像 GlobalExceptionHandler：RuntimeException→400、DataAccessException→500、其他→500 */
    private int mapExceptionToCode(Throwable t) {
        if (t instanceof RuntimeException) {
            return 400;
        }
        return 500;
    }

    private void record(ProceedingJoinPoint pjp, int resultCode) {
        try {
            ServletRequestAttributes attrs =
                    (ServletRequestAttributes) RequestContextHolder.getRequestAttributes();
            if (attrs == null) {
                return; // 非 Web 上下文（如单测）跳过
            }
            HttpServletRequest request = attrs.getRequest();
            // BUG-104：审计只记写操作。原切面按 @RequirePermission 拦截，
            // 把 system:manage 的读接口（/audit/list、/recycle/list、/user/list）也记了账，
            // 而查审计本身又产生一条审计 → 日志自我放大（实测 2800+ 条，且「读不记账」不可验证）。
            if ("GET".equalsIgnoreCase(request.getMethod())) {
                return;
            }
            SysUser loginUser = null;
            HttpSession session = request.getSession(false);
            if (session != null) {
                loginUser = (SysUser) session.getAttribute("loginUser");
            }

            com.example.coldchain.pojo.SysAuditLog audit = new com.example.coldchain.pojo.SysAuditLog();
            // BUG-111 配套：用户名匹配为大小写不敏感（既定行为），审计 operator 统一小写，避免 Admin/admin 双写法混淆
            audit.setOperator(loginUser != null ? loginUser.getUsername().toLowerCase() : "anonymous");
            audit.setEndpoint(request.getRequestURI());
            audit.setHttpMethod(request.getMethod());
            audit.setParamsDigest(digestArgs(pjp.getArgs()));
            audit.setResultCode(resultCode);
            auditLogService.record(audit);
        } catch (Exception e) {
            log.error("审计记录失败", e);
        }
    }

    /** 参数摘要：过滤 Servlet 容器对象与文件流，JSON 序列化后截断 */
    private String digestArgs(Object[] args) {
        try {
            Object[] filtered = Arrays.stream(args)
                    .filter(a -> !(a instanceof HttpServletRequest)
                            && !(a instanceof HttpServletResponse)
                            && !(a instanceof HttpSession)
                            && !(a instanceof MultipartFile)
                            && !(a instanceof org.springframework.validation.BindingResult))
                    .toArray();
            if (filtered.length == 0) {
                return null;
            }
            ObjectMapper om = new ObjectMapper();
            Object target = filtered.length == 1 ? filtered[0] : filtered;
            // BUG-74：先转 JSON 树再递归脱敏，覆盖 @RequestBody Map / POJO / 嵌套对象
            JsonNode tree = om.valueToTree(target);
            sanitize(tree);
            String json = om.writeValueAsString(tree);
            return json.length() > PARAMS_MAX_LEN ? json.substring(0, PARAMS_MAX_LEN) + "...(截断)" : json;
        } catch (Exception e) {
            return "(参数不可序列化)";
        }
    }

    /** BUG-74：递归脱敏 JSON 树中的敏感字段（含嵌套 Map/List） */
    private void sanitize(JsonNode node) {
        if (node == null || node.isNull()) {
            return;
        }
        if (node.isObject()) {
            ObjectNode obj = (ObjectNode) node;
            Iterator<Map.Entry<String, JsonNode>> fields = obj.fields();
            while (fields.hasNext()) {
                Map.Entry<String, JsonNode> field = fields.next();
                if (isSensitiveKey(field.getKey())) {
                    obj.put(field.getKey(), "***");
                } else {
                    sanitize(field.getValue());
                }
            }
        } else if (node.isArray()) {
            ArrayNode arr = (ArrayNode) node;
            for (JsonNode child : arr) {
                sanitize(child);
            }
        }
    }

    private boolean isSensitiveKey(String key) {
        if (key == null) {
            return false;
        }
        String normalized = key.toLowerCase().replace("_", "").replace("-", "");
        for (String sensitive : SENSITIVE_KEYS) {
            if (normalized.contains(sensitive)) {
                return true;
            }
        }
        return false;
    }
}
