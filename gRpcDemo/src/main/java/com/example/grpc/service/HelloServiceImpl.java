package com.example.grpc.service;
import com.example.grpc.*;
import demo.*;
import io.grpc.stub.StreamObserver;
import net.devh.boot.grpc.server.service.GrpcService;
import com.example.grpc.*;

import java.text.SimpleDateFormat;
import java.util.Date;

@GrpcService  // 自动注册为 gRPC 服务
public class HelloServiceImpl extends HelloServiceGrpc.HelloServiceImplBase {

    @Override
    public void sayHello(HelloRequest request, StreamObserver<HelloResponse> responseObserver) {
        System.out.println("收到客户端请求: name=" + request.getName() + ", age=" + request.getAge());

        // 构建响应
        String greeting = "你好, " + request.getName() + "! 你的年龄是 " + request.getAge() + " 岁。";
        String timestamp = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss").format(new Date());

        HelloResponse response = HelloResponse.newBuilder()
                .setGreeting(greeting)
                .setStatus(200)
                .setTimestamp(timestamp)
                .build();

        // 发送响应
        responseObserver.onNext(response);
        responseObserver.onCompleted();

        System.out.println("已发送响应给客户端");
    }

    @Override
    public void addNumbers(AddRequest request, StreamObserver<AddResponse> responseObserver) {
        System.out.println("收到加法请求: " + request.getNum1() + " + " + request.getNum2());

        int result = request.getNum1() + request.getNum2();
        String message = request.getNum1() + " + " + request.getNum2() + " = " + result;

        AddResponse response = AddResponse.newBuilder()
                .setResult(result)
                .setMessage(message)
                .build();

        responseObserver.onNext(response);
        responseObserver.onCompleted();

        System.out.println("加法结果: " + message);
    }
}