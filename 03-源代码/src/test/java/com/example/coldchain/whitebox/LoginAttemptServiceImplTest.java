package com.example.coldchain.whitebox;

import com.example.coldchain.service.LoginAttemptService;
import com.example.coldchain.service.impl.LoginAttemptServiceImpl;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.lang.reflect.Field;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 白盒单测 · F-07 登录防暴破（纯内存逻辑，无需 DB / Spring）
 * 覆盖：5 次锁定、锁定期间拒绝、clear 清零、到期自动解锁、失败计数上限不再累加
 */
@DisplayName("白盒-F07 登录锁定计数")
class LoginAttemptServiceImplTest {

    private LoginAttemptService svc;

    @BeforeEach
    void setUp() {
        svc = new LoginAttemptServiceImpl();
    }

    @Test
    @DisplayName("不足5次不锁定")
    void fewerThanFiveFailures_notLocked() {
        for (int i = 0; i < 4; i++) svc.recordFailure("u1");
        assertEquals(0, svc.lockedSeconds("u1"), "4 次失败不应锁定");
    }

    @Test
    @DisplayName("连续5次失败触发锁定")
    void fiveFailures_locksAccount() {
        for (int i = 0; i < 5; i++) svc.recordFailure("u2");
        assertTrue(svc.lockedSeconds("u2") > 0, "第 5 次失败应锁定，剩余秒数 > 0");
        assertTrue(svc.lockedSeconds("u2") <= 600, "锁定时长不应超过 10 分钟");
    }

    @Test
    @DisplayName("登录成功clear后立即清零")
    void clear_resetsCounter() {
        for (int i = 0; i < 5; i++) svc.recordFailure("u3");
        assertTrue(svc.lockedSeconds("u3") > 0, "5 次失败应先锁定");
        svc.clear("u3");
        assertEquals(0, svc.lockedSeconds("u3"), "clear 后应解锁");
        // 清零后再错 4 次不应重新锁定
        for (int i = 0; i < 4; i++) svc.recordFailure("u3");
        assertEquals(0, svc.lockedSeconds("u3"), "清零后计数从头算");
    }

    @Test
    @DisplayName("锁定期内重复失败不再累加(锁定到期不延长)")
    void failuresDuringLock_doNotExtend() throws Exception {
        for (int i = 0; i < 5; i++) svc.recordFailure("u4");
        int before = svc.lockedSeconds("u4");
        for (int i = 0; i < 10; i++) svc.recordFailure("u4");
        int after = svc.lockedSeconds("u4");
        assertTrue(after <= before, "锁定期间失败不应延长锁定期");
    }

    @Test
    @DisplayName("到期自动解锁(反射改lockUntil避免真等10分钟)")
    void lockExpired_autoUnlock() throws Exception {
        for (int i = 0; i < 5; i++) svc.recordFailure("u5");
        // 白盒技巧：反射把 Attempt.lockUntil 改到过去，验证到期自动清除分支
        Field attemptsField = LoginAttemptServiceImpl.class.getDeclaredField("attempts");
        attemptsField.setAccessible(true);
        @SuppressWarnings("unchecked")
        Map<String, Object> attempts = (Map<String, Object>) attemptsField.get(svc);
        Object attempt = attempts.get("u5");
        assertNotNull(attempt);
        Field lockUntil = attempt.getClass().getDeclaredField("lockUntil");
        lockUntil.setAccessible(true);
        lockUntil.setLong(attempt, System.currentTimeMillis() - 1000);
        assertEquals(0, svc.lockedSeconds("u5"), "到期应返回 0 并清除");
        assertFalse(attempts.containsKey("u5"), "到期后应从 Map 移除");
    }

    @Test
    @DisplayName("未知用户查询不抛异常")
    void unknownUser_returnsZero() {
        assertEquals(0, svc.lockedSeconds("never-existed"));
        assertDoesNotThrow(() -> svc.clear("never-existed"));
    }
}
