package com.example.coldchain.service.impl;

import com.example.coldchain.service.LoginAttemptService;
import org.springframework.stereotype.Service;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** F-07：内存计数（重启即清零，无需新表；阈值 5 次，锁定 10 分钟） */
@Service
public class LoginAttemptServiceImpl implements LoginAttemptService {

    private static final int MAX_FAILURES = 5;
    private static final long LOCK_MILLIS = 10L * 60 * 1000;

    private static class Attempt {
        int failures;
        long lockUntil;
    }

    private final Map<String, Attempt> attempts = new ConcurrentHashMap<>();

    @Override
    public int lockedSeconds(String username) {
        Attempt a = attempts.get(username);
        if (a == null || a.lockUntil == 0) return 0;
        long remain = a.lockUntil - System.currentTimeMillis();
        if (remain <= 0) {
            attempts.remove(username); // 到期自动解锁
            return 0;
        }
        return (int) Math.ceil(remain / 1000.0);
    }

    @Override
    public void recordFailure(String username) {
        Attempt a = attempts.computeIfAbsent(username, k -> new Attempt());
        if (a.lockUntil > System.currentTimeMillis()) return;
        a.failures++;
        if (a.failures >= MAX_FAILURES) {
            a.lockUntil = System.currentTimeMillis() + LOCK_MILLIS;
        }
    }

    @Override
    public void clear(String username) {
        attempts.remove(username);
    }
}
