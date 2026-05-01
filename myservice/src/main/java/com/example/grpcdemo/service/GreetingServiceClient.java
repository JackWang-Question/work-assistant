package com.example.grpcdemo.service;

import io.grpc.StatusRuntimeException;
import lombok.extern.slf4j.Slf4j;
import net.devh.boot.grpc.client.inject.GrpcClient;
import org.springframework.stereotype.Service;

@Service
@Slf4j
public class GreetingServiceClient {

    // 注入 gRPC 客户端 Stub
    @GrpcClient("greeting-service")
    private GreetingServiceGrpc.GreetingServiceBlockingStub blockingStub;

    /**
     * 调用 SayHello 服务
     */
    public String sayHello(String name) {
        try {
            log.info("调用 gRPC SayHello 服务: name={}", name);

            // 1. 构建请求
            HelloRequest request = HelloRequest.newBuilder()
                    .setName(name)
                    .build();

            // 2. 调用 gRPC 服务（同步阻塞调用）
            HelloResponse response = blockingStub.sayHello(request);

            // 3. 处理响应
            String result = String.format("响应: %s (时间: %s)",
                    response.getGreeting(), response.getTimestamp());

            log.info("SayHello 调用成功: {}", result);
            return result;

        } catch (StatusRuntimeException e) {
            log.error("gRPC 调用失败: {}", e.getStatus());
            return "gRPC 调用失败: " + e.getStatus().getDescription();
        }
    }

    /**
     * 调用 GetUserInfo 服务
     */
    public String getUserInfo(String userId) {
        try {
            log.info("调用 gRPC GetUserInfo 服务: userId={}", userId);

            // 构建请求
            UserRequest request = UserRequest.newBuilder()
                    .setUserId(userId)
                    .build();

            // 调用 gRPC 服务
            UserResponse response = blockingStub.getUserInfo(request);

            // 处理响应
            String result = String.format("用户信息: ID=%s, 姓名=%s, 邮箱=%s, 年龄=%d, 状态=%s",
                    response.getUserId(),
                    response.getUsername(),
                    response.getEmail(),
                    response.getAge(),
                    response.getStatus());

            log.info("GetUserInfo 调用成功: {}", result);
            return result;

        } catch (StatusRuntimeException e) {
            log.error("gRPC 调用失败", e);
            return "获取用户信息失败: " + e.getStatus().getDescription();
        }
    }

    /**
     * 调用 Calculate 服务
     */
    public String calculate(double num1, double num2, String operation) {
        try {
            log.info("调用 gRPC Calculate 服务: {} {} {}", num1, operation, num2);

            // 转换操作符
            CalculateRequest.Operation op;
            switch (operation.toUpperCase()) {
                case "ADD": op = CalculateRequest.Operation.ADD; break;
                case "SUBTRACT": op = CalculateRequest.Operation.SUBTRACT; break;
                case "MULTIPLY": op = CalculateRequest.Operation.MULTIPLY; break;
                case "DIVIDE": op = CalculateRequest.Operation.DIVIDE; break;
                default: throw new IllegalArgumentException("不支持的操作: " + operation);
            }

            // 构建请求
            CalculateRequest request = CalculateRequest.newBuilder()
                    .setNum1(num1)
                    .setNum2(num2)
                    .setOperation(op)
                    .build();

            // 调用 gRPC 服务
            CalculateResponse response = blockingStub.calculate(request);

            // 处理响应
            String result;
            if (response.getSuccess()) {
                result = String.format("计算结果: %s", response.getMessage());
            } else {
                result = String.format("计算失败: %s", response.getMessage());
            }

            log.info("Calculate 调用完成: {}", result);
            return result;

        } catch (StatusRuntimeException e) {
            log.error("gRPC 调用失败", e);
            return "计算失败: " + e.getStatus().getDescription();
        } catch (IllegalArgumentException e) {
            log.error("参数错误", e);
            return "参数错误: " + e.getMessage();
        }
    }
}