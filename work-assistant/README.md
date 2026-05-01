# 办公智能助手

基于多 Agent 协作的文档问答系统，支持 PDF、Word、图片等多种文档格式的智能解析和问答。

## 项目特性

- **多 Agent 协作架构**: 采用 LangGraph 实现 Agent 状态编排，支持复杂任务分解
- **混合检索策略**: 结合向量检索和 BM25 关键词检索，提高召回率
- **事实核查机制**: 自动验证生成答案的准确性
- **完整的可观测性**: 执行轨迹追踪、性能监控、错误分析
- **多层缓存机制**: 查询缓存、向量缓存、嵌入缓存，提升响应速度
- **熔断降级保护**: 自动熔断和优雅降级，保障系统可用性

## 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                      用户界面层                              │
│                    (Streamlit)                              │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      API 服务层                              │
│              (FastAPI + 安全中间件)                           │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    Agent 协作层                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │
│  │ 路由Agent │→│ 检索Agent │→│ 判断Agent │→│ 生成Agent │    │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘    │
│       │                                        │            │
│       └────────────────────────────────────────┘            │
│                              ▼                              │
│                    ┌──────────────┐                         │
│                    │ 核查Agent    │                         │
│                    └──────────────┘                         │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    存储与检索层                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐                 │
│  │ ChromaDB │  │ BM25索引  │  │ 文件存储  │                 │
│  └──────────┘  └──────────┘  └──────────┘                 │
└─────────────────────────────────────────────────────────────┘
```

## 快速开始

### 环境要求

- Python 3.11+
- 8GB+ 内存
- （可选）GPU 支持

### 安装步骤

1. **克隆项目**
```bash
git clone https://github.com/your-repo/work-assistant.git
cd work-assistant
```

2. **创建虚拟环境**
```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate
```

3. **安装依赖**
```bash
pip install -r requirements.txt
```

4. **配置环境变量**

创建 `.env` 文件：
```env
# LLM 模型配置
DEEPSEEK_API_KEY=your_deepseek_api_key
DEEPSEEK_API_BASE=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat

# 嵌入模型配置
SILICONFLOW_API_KEY=your_siliconflow_api_key
SILICONFLOW_API_BASE=https://api.siliconflow.cn/v1
EMBEDDING_MODEL=Qwen/Qwen3-Embedding-4B
RERANKER_MODEL=Qwen/Qwen3-Reranker-4B

# 日志配置
LOG_LEVEL=INFO
LOG_FORMAT=json

# 缓存配置
CACHE_MAX_SIZE=1000
CACHE_TTL_SECONDS=3600
```

5. **启动服务**

**方式一：直接运行**
```bash
# 启动后端服务
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

# 启动前端界面（另一个终端）
streamlit run frontend/app.py
```

**方式二：使用启动脚本**
```bash
# Windows
start.bat

# Linux/macOS
./start.sh
```

### 访问应用

- 前端界面: http://localhost:8501
- API 文档: http://localhost:8000/docs
- 健康检查: http://localhost:8000/health

## API 参考

### 文档上传

```http
POST /api/v1/upload
Content-Type: multipart/form-data

参数:
  file: 上传的文件（PDF、Word、TXT、图片）

响应:
{
  "status": "success",
  "message": "文档处理完成",
  "data": {
    "file_path": "uploads/example.pdf",
    "result": {...}
  }
}
```

### 问答查询

```http
POST /api/v1/query
Content-Type: application/x-www-form-urlencoded

参数:
  question: 用户问题

响应:
{
  "status": "success",
  "data": {
    "answer": "生成的答案",
    "feedback": "事实核查反馈",
    "sources": [...],
    "trace_id": "uuid",
    "cached": false
  }
}
```

### 系统监控

```http
GET /api/v1/metrics

响应:
{
  "status": "success",
  "data": {
    "agent_count": 5,
    "successful_queries": 100,
    "failed_queries": 2,
    "memory_usage": "256MB",
    "uptime": "1h 30m"
  }
}
```

### 缓存管理

```http
GET /api/v1/cache/stats
POST /api/v1/cache/clear
```

## 项目结构

```
work-assistant/
├── backend/
│   ├── agents/              # Agent 实现
│   │   ├── document_parser.py
│   │   ├── knowledge_builder.py
│   │   ├── task_router.py
│   │   ├── retriever.py
│   │   ├── relevance_judge.py
│   │   ├── synthesizer.py
│   │   └── fact_checker.py
│   ├── models/              # 模型管理
│   │   ├── model_interface.py
│   │   ├── plugin_manager.py
│   │   └── plugins.py
│   ├── utils/               # 工具模块
│   │   ├── cache.py         # 缓存系统
│   │   ├── retry.py         # 重试和熔断
│   │   ├── security.py      # 安全模块
│   │   ├── logging_config.py
│   │   ├── vector_store.py
│   │   ├── bm25_index.py
│   │   └── file_handler.py
│   ├── observability/       # 可观测性
│   │   ├── metrics_collector.py
│   │   ├── trace_visualizer.py
│   │   └── bad_case_analyzer.py
│   ├── evaluation/          # 评估系统
│   │   ├── offline_evaluator.py
│   │   └── answer_evaluator.py
│   ├── api.py               # API 路由
│   └── main.py              # 应用入口
├── frontend/
│   └── app.py               # Streamlit 前端
├── logs/                    # 日志目录
├── uploads/                 # 上传文件目录
├── .cache/                  # 缓存目录
├── .env                     # 环境配置
├── requirements.txt         # Python 依赖
├── Dockerfile              # Docker 配置
├── docker-compose.yml      # Docker Compose
├── start.sh                # Linux 启动脚本
└── start.bat               # Windows 启动脚本
```

## Docker 部署

### 构建镜像

```bash
docker build -t work-assistant:latest .
```

### 使用 Docker Compose

```bash
docker-compose up -d
```

### 环境变量配置

在 Docker Compose 中配置环境变量：

```yaml
services:
  backend:
    environment:
      - DEEPSEEK_API_KEY=${DEEPSEEK_API_KEY}
      - SILICONFLOW_API_KEY=${SILICONFLOW_API_KEY}
```

## 配置说明

### Agent 配置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `AGENT_TIMEOUT` | Agent 执行超时时间 | 30 |
| `MAX_RETRY_ATTEMPTS` | 最大重试次数 | 3 |
| `CIRCUIT_BREAKER_THRESHOLD` | 熔断阈值 | 5 |

### 检索配置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `EMBEDDING_DIMENSION` | 向量维度 | 1024 |
| `MAX_RESULTS` | 最大返回结果数 | 5 |
| `BM25_K1` | BM25 参数 k1 | 1.5 |
| `BM25_B` | BM25 参数 b | 0.75 |

### 缓存配置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `CACHE_MAX_SIZE` | 最大缓存条目 | 1000 |
| `CACHE_TTL_SECONDS` | 缓存过期时间 | 3600 |

### 安全配置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `RATE_LIMIT_REQUESTS` | 速率限制请求数 | 100 |
| `RATE_LIMIT_WINDOW` | 速率限制时间窗口 | 60 |
| `MAX_FILE_SIZE` | 最大文件大小 | 50MB |

## 开发指南

### 添加新的 Agent

1. 在 `backend/agents/` 创建新 Agent 文件
2. 继承基础 Agent 接口
3. 在 `backend/main.py` 中注册

### 添加新的模型插件

1. 在 `backend/models/plugins.py` 中实现模型类
2. 继承对应的模型接口（LLMModel 或 EmbeddingModel）
3. 在 PluginModelManager 中注册

### 运行测试

```bash
pytest tests/ -v
```

## 故障排查

### 常见问题

1. **模型加载失败**
   - 检查 API Key 是否正确配置
   - 验证网络连接是否正常
   - 查看日志获取详细错误信息

2. **向量数据库初始化失败**
   - 确保有足够的磁盘空间
   - 检查 ChromaDB 依赖是否正确安装

3. **缓存失效**
   - 重启服务会清空内存缓存
   - 检查缓存配置是否正确

### 日志位置

- 应用日志: `logs/app.log`
- 错误日志: `logs/error.log`

## 许可证

MIT License

## 贡献指南

欢迎提交 Issue 和 Pull Request。
