package com.example.coldchain.integration;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Disabled;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 集成/API 契约测试骨架（审查报告"18 条用例清单"的落地起点）
 *
 * 启用条件（满足其一后移除 @Disabled）：
 * 1. 本机起真实 MySQL(transport_db) 并注释 src/test/resources/application.properties 中的 H2 配置；
 * 2. 或引入 testcontainers-mysql 用容器起库（推荐，可复现）。
 *
 * 当前默认 H2 内存库无表结构，直接运行会因 SQL 报错，故先 @Disabled。
 */
@Disabled("待接入真实 MySQL 或 testcontainers 环境后启用")
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@AutoConfigureMockMvc
class ApiContractTest {

    @Autowired
    private MockMvc mockMvc;

    @BeforeEach
    void setUp() {
        // TODO: 用 @Sql 或 JDBC 种子数据（admin 账号、路线/车辆/司机各一条），用例间唯一数据 + 清理
    }

    /** 对应审查报告用例 #1/#2：未登录访问业务接口必须 401 JSON（修复拦截器白名单后的回归红线） */
    @Test
    void unauthenticatedRequest_returns401Json() throws Exception {
        mockMvc.perform(get("/trace/query").param("taskNo", "TK-ANY"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value(401))
                .andExpect(jsonPath("$.msg").isNotEmpty());
    }

    /** 对应审查报告用例 #5：错误密码登录返回 401 文案 */
    @Test
    void login_wrongPassword_returns401() throws Exception {
        String body = "{\"username\":\"admin\",\"password\":\"wrong-password\"}";
        mockMvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                        .post("/api/login")
                        .contentType("application/json")
                        .content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code").value(401));
    }

    /** 对应审查报告用例 #7：/user/list 响应不得出现 password/salt 字段（脱敏回归红线） */
    @Test
    void userList_neverExposesPasswordOrSalt() throws Exception {
        // 前置：先登录拿到 session，再请求 /user/list
        // TODO: 补登录 + session 复用后断言 jsonPath("$.data[*].password").doesNotExist()
    }
}
