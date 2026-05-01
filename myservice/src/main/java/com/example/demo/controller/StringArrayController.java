package com.example.demo.controller;


import com.example.demo.dto.UserTags;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

@RestController
@RequestMapping("/api/arrays")
public class StringArrayController {

    // =============== GET 请求示例 ===============

    /**
     * 1. 基本字符串数组参数（逗号分隔）
     * GET /api/arrays/basic?tags=java,spring,boot
     */
    @GetMapping("/basic")
    public String basicArray(@RequestParam String[] tags) {
        return "标签: " + Arrays.toString(tags) +
                ", 数量: " + tags.length;
    }

    /**
     * 2. 使用List接收数组
     * GET /api/arrays/list?names=Alice&names=Bob&names=Charlie
     */
    @GetMapping("/list")
    public String listArray(@RequestParam List<String> names) {
        return "名字列表: " + names +
                ", 总数: " + names.size();
    }

    /**
     * 3. 带默认值的数组
     * GET /api/arrays/default 或 GET /api/arrays/default?skills=java
     */
    @GetMapping("/default")
    public String withDefault(@RequestParam(defaultValue = "java,spring") String[] skills) {
        return "技能: " + Arrays.toString(skills);
    }

    /**
     * 4. 可选数组参数
     * GET /api/arrays/optional 或 GET /api/arrays/optional?colors=red,blue
     */
    @GetMapping("/optional")
    public String optionalArray(@RequestParam(required = false) String[] colors) {
        if (colors == null || colors.length == 0) {
            return "未传入颜色参数";
        }
        return "颜色数组: " + Arrays.toString(colors);
    }

    /**
     * 5. 多个数组参数
     * GET /api/arrays/multi?category=tech&category=sports&tags=java&tags=football
     */
    @GetMapping("/multi")
    public String multiArrays(
            @RequestParam List<String> category,
            @RequestParam(required = false) List<String> tags) {
        String result = "分类: " + category;
        if (tags != null && !tags.isEmpty()) {
            result += ", 标签: " + tags;
        }
        return result;
    }

    // =============== POST 请求示例 ===============

    /**
     * 6. 通过JSON接收字符串数组
     * POST /api/arrays/json
     * Body: ["apple", "banana", "orange"]
     */
    @PostMapping("/json")
    public String jsonArray(@RequestBody String[] fruits) {
        String fruitsStr = String.join(", ", fruits);
        return "水果: " + fruitsStr +
                ", 数量: " + fruits.length;
    }

    /**
     * 7. 通过JSON接收字符串列表
     * POST /api/arrays/json-list
     * Body: ["red", "green", "blue"]
     */
    @PostMapping("/json-list")
    public String jsonList(@RequestBody List<String> colors) {
        return "颜色列表: " + colors +
                ", 第一个: " + (colors.isEmpty() ? "无" : colors.get(0));
    }

    /**
     * 8. 使用DTO对象接收数组
     * POST /api/arrays/dto
     * Body: {"username": "john", "tags": ["dev", "java", "spring"]}
     */
    @PostMapping("/dto")
    public String dtoArray(@RequestBody UserTags userTags) {
        return "用户: " + userTags.getUsername() +
                ", 标签: " + userTags.getTags() +
                ", 标签数: " + userTags.getTags().size();
    }

    /**
     * 9. 使用Map接收复杂数据
     * POST /api/arrays/map
     * Body: {"name": "test", "items": ["item1", "item2"]}
     */
    @PostMapping("/map")
    public String mapArray(@RequestBody Map<String, Object> data) {
        @SuppressWarnings("unchecked")
        List<String> items = (List<String>) data.get("items");
        return "名称: " + data.get("name") +
                ", 项目: " + items;
    }

    // =============== 路径参数示例 ===============

    /**
     * 10. 路径中的数组（逗号分隔）
     * GET /api/arrays/path/java,spring,boot
     */
    @GetMapping("/path/{items}")
    public String pathArray(@PathVariable String[] items) {
        return "路径参数: " + Arrays.toString(items);
    }

    // =============== 实用功能示例 ===============

    /**
     * 11. 数组去重
     * GET /api/arrays/unique?words=hello,world,hello,spring,world
     */
    @GetMapping("/unique")
    public String uniqueArray(@RequestParam String[] words) {
        List<String> unique = Arrays.stream(words)
                .distinct()
                .collect(Collectors.toList());
        return "原始: " + Arrays.toString(words) +
                ", 去重后: " + unique +
                ", 减少: " + (words.length - unique.size()) + "个重复";
    }

    /**
     * 12. 数组排序
     * GET /api/arrays/sort?names=Charlie,Alice,Bob
     */
    @GetMapping("/sort")
    public String sortArray(@RequestParam String[] names) {
        String[] sorted = Arrays.copyOf(names, names.length);
        Arrays.sort(sorted);
        return "原始: " + Arrays.toString(names) +
                ", 排序后: " + Arrays.toString(sorted);
    }

    /**
     * 13. 数组搜索
     * GET /api/arrays/search?keywords=java,spring,boot,python&target=spring
     */
    @GetMapping("/search")
    public String searchArray(
            @RequestParam String[] keywords,
            @RequestParam String target) {
        boolean found = Arrays.asList(keywords).contains(target);
        return "关键词: " + Arrays.toString(keywords) +
                ", 搜索 '" + target + "': " + (found ? "找到" : "未找到");
    }

    /**
     * 14. 数组合并
     * GET /api/arrays/merge?arr1=a,b,c&arr2=1,2,3
     */
    @GetMapping("/merge")
    public String mergeArrays(
            @RequestParam String[] arr1,
            @RequestParam String[] arr2) {
        List<String> merged = new ArrayList<>();
        merged.addAll(Arrays.asList(arr1));
        merged.addAll(Arrays.asList(arr2));
        return "数组1: " + Arrays.toString(arr1) +
                ", 数组2: " + Arrays.toString(arr2) +
                ", 合并后: " + merged;
    }

    /**
     * 15. 数组统计
     * GET /api/arrays/stats?words=apple,banana,apple,orange,banana,apple
     */
    @GetMapping("/stats")
    public String arrayStats(@RequestParam String[] words) {
        Map<String, Long> counts = Arrays.stream(words)
                .collect(Collectors.groupingBy(
                        word -> word,
                        Collectors.counting()
                ));

        String mostCommon = counts.entrySet().stream()
                .max(Map.Entry.comparingByValue())
                .map(Map.Entry::getKey)
                .orElse("无");

        return "单词: " + Arrays.toString(words) +
                "\n统计: " + counts +
                "\n最常用: '" + mostCommon + "' 出现 " +
                counts.getOrDefault(mostCommon, 0L) + " 次";
    }

    /**
     * 16. 字符串数组转大写
     * GET /api/arrays/uppercase?names=alice,bob,charlie
     */
    @GetMapping("/uppercase")
    public String toUppercase(@RequestParam String[] names) {
        String[] upper = Arrays.stream(names)
                .map(String::toUpperCase)
                .toArray(String[]::new);
        return "原始: " + Arrays.toString(names) +
                "\n大写: " + Arrays.toString(upper);
    }

    /**
     * 17. 过滤数组
     * GET /api/arrays/filter?items=apple,banana,avocado,apricot&prefix=a
     */
    @GetMapping("/filter")
    public String filterArray(
            @RequestParam String[] items,
            @RequestParam String prefix) {
        List<String> filtered = Arrays.stream(items)
                .filter(item -> item.startsWith(prefix))
                .collect(Collectors.toList());
        return "所有项目: " + Arrays.toString(items) +
                "\n以 '" + prefix + "' 开头: " + filtered;
    }

    /**
     * 18. 数组转字符串
     * GET /api/arrays/join?words=Hello,World,from,Spring,Boot&delimiter=-
     */
    @GetMapping("/join")
    public String joinArray(
            @RequestParam String[] words,
            @RequestParam(defaultValue = " ") String delimiter) {
        String joined = String.join(delimiter, words);
        return "单词: " + Arrays.toString(words) +
                "\n连接符: '" + delimiter + "'" +
                "\n结果: " + joined;
    }
}