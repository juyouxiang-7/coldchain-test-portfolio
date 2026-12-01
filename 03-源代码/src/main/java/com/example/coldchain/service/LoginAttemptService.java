package com.example.coldchain.service;

/** F-07：登录失败计数与临时锁定（按用户名维度） */
public interface LoginAttemptService {
    /** 是否被锁定；返回锁定剩余秒数，0 表示未锁定 */
    int lockedSeconds(String username);
    /** 登录失败 +1；达到阈值自动锁定 10 分钟 */
    void recordFailure(String username);
    /** 登录成功清零 */
    void clear(String username);
}
