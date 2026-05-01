package com.example.demo.dto;

import java.util.List;

public class UserTags {
    private String username;
    private List<String> tags;

    // 必须有无参构造器和getter/setter
    public UserTags() {}

    public UserTags(String username, List<String> tags) {
        this.username = username;
        this.tags = tags;
    }

    // Getter和Setter
    public String getUsername() { return username; }
    public void setUsername(String username) { this.username = username; }

    public List<String> getTags() { return tags; }
    public void setTags(List<String> tags) { this.tags = tags; }
}