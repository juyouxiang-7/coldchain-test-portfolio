package com.example.coldchain;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@EnableScheduling
// 关键：扫描mapper包下所有接口
@MapperScan("com.example.coldchain.mapper")
public class ColdChainApplication {
    public static void main(String[] args) {
        SpringApplication.run(ColdChainApplication.class, args);
    }
}