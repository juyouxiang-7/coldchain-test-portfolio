package com.example.coldchain.whitebox;

import com.example.coldchain.service.impl.AutoDispatchServiceImpl;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.Collections;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 白盒单测 · BUG-161 回归：自动派车单号并发生成不撞号
 * 原实现：报关单号 = CD + 秒级时间戳 + 3 位随机 → 同一秒并发确认撞 uq_declaration_no（压测 5 线程 2/425）
 * 修复后：前缀 + 毫秒时间戳 + 4 位循环序列（AtomicInteger），同进程内并发唯一
 * 本测试不碰 DB / Spring，只测单号生成器本身
 */
@DisplayName("白盒-BUG161 自动派车单号生成并发唯一")
class OrderNoGeneratorTest {

    @Test
    @DisplayName("单号格式：前缀 + 21 位数字（17 位毫秒 + 4 位序列）")
    void formatShouldBePrefixPlus21Digits() {
        String cd = AutoDispatchServiceImpl.nextNo("CD");
        String t = AutoDispatchServiceImpl.nextNo("T");
        assertTrue(cd.matches("^CD\\d{21}$"), "报关单号格式异常: " + cd);
        assertTrue(t.matches("^T\\d{21}$"), "任务号格式异常: " + t);
        assertEquals(23, cd.length());
        assertEquals(22, t.length());
    }

    @Test
    @DisplayName("8 线程 × 100 并发生成：报关单号 / 任务号均无重复")
    void concurrentGenerationShouldBeUnique() throws Exception {
        final int threads = 8;
        final int perThread = 100;
        ExecutorService pool = Executors.newFixedThreadPool(threads);
        final Set<String> cdNos = Collections.synchronizedSet(new HashSet<String>());
        final Set<String> taskNos = Collections.synchronizedSet(new HashSet<String>());
        final CountDownLatch start = new CountDownLatch(1);
        final CountDownLatch done = new CountDownLatch(threads);

        for (int i = 0; i < threads; i++) {
            pool.submit(new Runnable() {
                @Override
                public void run() {
                    try {
                        start.await();
                        for (int j = 0; j < perThread; j++) {
                            cdNos.add(AutoDispatchServiceImpl.nextNo("CD"));
                            taskNos.add(AutoDispatchServiceImpl.nextNo("T"));
                        }
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                    } finally {
                        done.countDown();
                    }
                }
            });
        }
        start.countDown();
        assertTrue(done.await(10, TimeUnit.SECONDS), "并发生成超时");
        pool.shutdownNow();

        assertEquals(threads * perThread, cdNos.size(), "报关单号出现重复（撞号回归）");
        assertEquals(threads * perThread, taskNos.size(), "任务号出现重复（撞号回归）");
    }
}
