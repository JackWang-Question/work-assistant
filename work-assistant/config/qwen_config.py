#!/usr/bin/env python3
"""
配置文件示例 - 指定使用 DeepSeek LLM 和 Qwen 嵌入/重排序模型
"""

# LLM 模型配置 (使用 DeepSeek)
LLM_PROVIDER = "api"
LLM_MODEL = "deepseek-chat"
DEEPSEEK_API_KEY = "YOUR_DEEPSEEK_API_KEY"
DEEPSEEK_API_BASE = "https://api.deepseek.com/v1"

# 嵌入模型配置 (使用 Qwen)
EMBEDDING_MODEL = "Qwen/Qwen3-Embedding-4B"
SILICONFLOW_API_KEY = "YOUR_SILICONFLOW_API_KEY"
SILICONFLOW_API_BASE = "https://api.siliconflow.cn/v1"

# 重排序模型配置 (使用 Qwen)
RERANKER_MODEL = "Qwen/Qwen3-Reranker-4B"

# 服务配置
SERVER_HOST = "localhost"
SERVER_PORT = 8000