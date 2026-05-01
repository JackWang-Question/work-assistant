package com.example.grpcdemo.controller;

import com.example.grpcdemo.service.GreetingServiceClient;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.HashMap;
import java.util.Map;

@Slf4j
@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class GreetingController {

    private final GreetingServiceClient greetingClient;

    /**
     * GET /api/hello?name=张三
     * 测试 gRPC SayHello 服务
     */
    @GetMapping("/hello")
    public ResponseEntity<Map<String, Object>> sayHello(
            @RequestParam(defaultValue = "World") String name) {

        log.info("REST API 调用: /api/hello?name={}", name);

        String result = greetingClient.sayHello(name);

        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "gRPC 调用成功");
        response.put("data", result);
        response.put("timestamp", System.currentTimeMillis());

        return ResponseEntity.ok(response);
    }

    /**
     * GET /api/user/{id}
     * 测试 gRPC GetUserInfo 服务
     */
    @GetMapping("/user/{id}")
    public ResponseEntity<Map<String, Object>> getUserInfo(@PathVariable String id) {

        log.info("REST API 调用: /api/user/{}", id);

        String result = greetingClient.getUserInfo(id);

        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "用户信息获取成功");
        response.put("data", result);
        response.put("timestamp", System.currentTimeMillis());

        return ResponseEntity.ok(response);
    }

    /**
     * POST /api/calculate
     * 测试 gRPC Calculate 服务
     * Body: {"num1": 10, "num2": 20, "operation": "ADD"}
     */
    @PostMapping("/calculate")
    public ResponseEntity<Map<String, Object>> calculate(
            @RequestBody CalculateRequest request) {

        log.info("REST API 调用: /api/calculate, 参数: {}", request);

        String result = greetingClient.calculate(
                request.getNum1(),
                request.getNum2(),
                request.getOperation());

        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "计算完成");
        response.put("data", result);
        response.put("timestamp", System.currentTimeMillis());

        return ResponseEntity.ok(response);
    }

    /**
     * GET /api/health
     * 健康检查端点
     */
    @GetMapping("/health")
    public ResponseEntity<Map<String, Object>> healthCheck() {
        Map<String, Object> health = new HashMap<>();
        health.put("status", "UP");
        health.put("service", "gRPC Demo");
        health.put("timestamp", System.currentTimeMillis());
        health.put("grpc_port", 9090);
        health.put("http_port", 8080);

        return ResponseEntity.ok(health);
    }

    /**
     * GET /api/demo
     * 演示所有 gRPC 功能
     */
    @GetMapping("/demo")
    public ResponseEntity<Map<String, Object>> demoAll() {

        Map<String, Object> results = new HashMap<>();

        // 测试所有 gRPC 方法
        results.put("sayHello", greetingClient.sayHello("开发者"));
        results.put("user1001", greetingClient.getUserInfo("1001"));
        results.put("user9999", greetingClient.getUserInfo("9999")); // 不存在的用户
        results.put("add", greetingClient.calculate(10, 5, "ADD"));
        results.put("divide", greetingClient.calculate(10, 0, "DIVIDE")); // 除零错误

        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "gRPC 功能演示");
        response.put("results", results);
        response.put("timestamp", System.currentTimeMillis());

        return ResponseEntity.ok(response);
    }

    // 内部请求类
    @lombok.Data
    @lombok.NoArgsConstructor
    @lombok.AllArgsConstructor
    public static class CalculateRequest {
        private double num1;
        private double num2;
        private String operation;
    }
}