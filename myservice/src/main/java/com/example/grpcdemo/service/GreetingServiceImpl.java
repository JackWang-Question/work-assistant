package com.example.grpcdemo.service;
import io.grpc.stub.StreamObserver;
import lombok.extern.slf4j.Slf4j;
import net.devh.boot.grpc.server.service.GrpcService;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.HashMap;
import java.util.Map;

@Slf4j
@Service
@GrpcService  // 关键注解：标记为 gRPC 服务
public class GreetingServiceImpl extends GreetingServiceGrpc.GreetingServiceImplBase {

    // 模拟用户数据库
    private final Map<String, UserResponse> userDatabase = new HashMap<>();

    public GreetingServiceImpl() {
        // 初始化一些测试用户
        userDatabase.put("1001", UserResponse.newBuilder()
                .setUserId("1001")
                .setUsername("张三")
                .setEmail("zhangsan@example.com")
                .setAge(25)
                .setStatus(UserResponse.UserStatus.ACTIVE)
                .build());

        userDatabase.put("1002", UserResponse.newBuilder()
                .setUserId("1002")
                .setUsername("李四")
                .setEmail("lisi@example.com")
                .setAge(30)
                .setStatus(UserResponse.UserStatus.ACTIVE)
                .build());
    }

    /**
     * 实现 SayHello 一元 RPC
     * 客户端发送一个 HelloRequest，服务端返回一个 HelloResponse
     */
    @Override
    public void sayHello(HelloRequest request,
                         StreamObserver<HelloResponse> responseObserver) {
        log.info("收到 SayHello 请求: name={}", request.getName());

        try {
            // 1. 处理业务逻辑
            String greeting = String.format("你好, %s! 欢迎使用 gRPC 服务.", request.getName());
            String timestamp = LocalDateTime.now()
                    .format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss"));

            // 2. 构建响应
            HelloResponse response = HelloResponse.newBuilder()
                    .setGreeting(greeting)
                    .setTimestamp(timestamp)
                    .build();

            // 3. 发送响应
            responseObserver.onNext(response);

            // 4. 完成响应
            responseObserver.onCompleted();

            log.info("SayHello 响应发送完成");

        } catch (Exception e) {
            log.error("处理 SayHello 请求时出错", e);
            responseObserver.onError(e);
        }
    }

    /**
     * 实现 GetUserInfo 一元 RPC
     * 根据用户ID获取用户信息
     */
    @Override
    public void getUserInfo(UserRequest request,
                            StreamObserver<UserResponse> responseObserver) {
        log.info("收到 GetUserInfo 请求: user_id={}", request.getUserId());

        try {
            String userId = request.getUserId();

            // 1. 从数据库获取用户
            UserResponse user = userDatabase.get(userId);

            if (user == null) {
                // 用户不存在，返回默认用户
                user = UserResponse.newBuilder()
                        .setUserId(userId)
                        .setUsername("未知用户")
                        .setEmail("unknown@example.com")
                        .setAge(0)
                        .setStatus(UserResponse.UserStatus.INACTIVE)
                        .build();
                log.warn("用户不存在: {}", userId);
            }

            // 2. 发送响应
            responseObserver.onNext(user);
            responseObserver.onCompleted();

            log.info("GetUserInfo 响应发送完成: user={}", user.getUsername());

        } catch (Exception e) {
            log.error("处理 GetUserInfo 请求时出错", e);
            responseObserver.onError(e);
        }
    }

    /**
     * 实现 Calculate 一元 RPC
     * 执行数学计算
     */
    @Override
    public void calculate(CalculateRequest request,
                          StreamObserver<CalculateResponse> responseObserver) {
        log.info("收到 Calculate 请求: {} {} {}",
                request.getNum1(), request.getOperation(), request.getNum2());

        try {
            double num1 = request.getNum1();
            double num2 = request.getNum2();
            CalculateRequest.Operation operation = request.getOperation();

            double result = 0;
            String message = "计算成功";
            boolean success = true;

            // 执行计算
            switch (operation) {
                case ADD:
                    result = num1 + num2;
                    message = String.format("%.2f + %.2f = %.2f", num1, num2, result);
                    break;

                case SUBTRACT:
                    result = num1 - num2;
                    message = String.format("%.2f - %.2f = %.2f", num1, num2, result);
                    break;

                case MULTIPLY:
                    result = num1 * num2;
                    message = String.format("%.2f × %.2f = %.2f", num1, num2, result);
                    break;

                case DIVIDE:
                    if (num2 == 0) {
                        success = false;
                        message = "错误：除数不能为0";
                        result = 0;
                    } else {
                        result = num1 / num2;
                        message = String.format("%.2f ÷ %.2f = %.2f", num1, num2, result);
                    }
                    break;

                default:
                    success = false;
                    message = "未知的计算操作";
            }

            // 构建响应
            CalculateResponse response = CalculateResponse.newBuilder()
                    .setResult(result)
                    .setMessage(message)
                    .setSuccess(success)
                    .build();

            // 发送响应
            responseObserver.onNext(response);
            responseObserver.onCompleted();

            log.info("Calculate 响应发送完成: {}", message);

        } catch (Exception e) {
            log.error("处理 Calculate 请求时出错", e);
            responseObserver.onError(e);
        }
    }
}