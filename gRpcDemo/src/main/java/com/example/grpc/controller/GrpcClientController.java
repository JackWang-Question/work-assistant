package com.example.grpc.controller;


import org.springframework.web.bind.annotation.*;


import org.springframework.beans.factory.annotation.Autowired;

@RestController
@RequestMapping("/api")
public class GrpcClientController {

    @Autowired
    private GrpcClientService grpcClientService;

    /**
     * 测试 gRPC Hello 调用
     * http://localhost:8080/api/hello?name=张三&age=25
     */
    @GetMapping("/hello")
    public String sayHello(@RequestParam String name,
                           @RequestParam(defaultValue = "20") int age) {
        return grpcClientService.sayHello(name, age);
    }

    /**
     * 测试 gRPC 加法调用
     * http://localhost:8080/api/add?num1=10&num2=20
     */
    @GetMapping("/add")
    public String addNumbers(@RequestParam int num1,
                             @RequestParam int num2) {
        return grpcClientService.addNumbers(num1, num2);
    }

    /**
     * 快速测试接口
     * http://localhost:8080/api/test
     */
    @GetMapping("/test")
    public String test() {
        String result1 = grpcClientService.sayHello("李四", 30);
        String result2 = grpcClientService.addNumbers(15, 25);

        return "测试结果1:\n" + result1 +
                "\n\n测试结果2:\n" + result2;
    }
}