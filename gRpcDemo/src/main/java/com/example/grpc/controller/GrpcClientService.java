package com.example.grpc.controller;

import com.example.grpc.*;
import demo.*;
import io.grpc.StatusRuntimeException;

import net.devh.boot.grpc.client.inject.GrpcClient;
import org.springframework.stereotype.Service;

import com.example.grpc.*;

@Service
public class GrpcClientService {

    @GrpcClient("hello-service")
    private HelloServiceGrpc.HelloServiceBlockingStub helloServiceStub;

    /**
     * 调用 SayHello 方法
     */
    public String sayHello(String name, int age) {
        try {
            HelloRequest request = HelloRequest.newBuilder()
                    .setName(name)
                    .setAge(age)
                    .build();

            HelloResponse response = helloServiceStub.sayHello(request);

            return "响应状态: " + response.getStatus() +
                    "\n问候语: " + response.getGreeting() +
                    "\n时间: " + response.getTimestamp();
        } catch (StatusRuntimeException e) {
            return "gRPC 调用失败: " + e.getStatus();
        }
    }

    /**
     * 调用 AddNumbers 方法
     */
    public String addNumbers(int num1, int num2) {
        try {
            AddRequest request = AddRequest.newBuilder()
                    .setNum1(num1)
                    .setNum2(num2)
                    .build();

            AddResponse response = helloServiceStub.addNumbers(request);

            return "计算结果: " + response.getMessage() +
                    "\n结果值: " + response.getResult();
        } catch (StatusRuntimeException e) {
            return "gRPC 调用失败: " + e.getStatus();
        }
    }
}