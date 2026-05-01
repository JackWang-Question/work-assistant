package com.example.grpcdemo;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class SimpleGrpcDemoApplication {
    public static void main(String[] args) {
        SpringApplication.run(SimpleGrpcDemoApplication.class, args);
        System.out.println("✅ gRPC Demo 应用启动成功!");
        System.out.println("✅ REST API: http://localhost:8080");
        System.out.println("✅ gRPC 服务: localhost:9090");
    }
}