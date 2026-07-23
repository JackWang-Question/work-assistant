# 办公智能助手 - 部署和启动说明

## 系统要求

- Python 3.8 或更高版本
- pip 包管理器
- Windows/Linux/macOS 系统

## 安装依赖

```bash
pip install -r requirements.txt
```

## 启动步骤

### 1. 启动后端服务

```bash
python backend/main.py
```

或者使用 uvicorn 启动：

```bash
uvicorn backend.main:app --host localhost --port 8000
```

### 2. 启动前端界面

```bash
streamlit run frontend/app.py
```

## API 接口说明

### 上传文档
```
POST /api/v1/upload
```
- 参数: file (上传的文件)
- 返回: 处理结果和文件路径

### 问答查询
```
POST /api/v1/query
```
- 参数: question (问题文本)
- 返回: 答案、反馈和参考来源

### 系统指标
```
GET /api/v1/metrics
```
- 返回: 系统运行指标

### 执行轨迹
```
GET /api/v1/trace/{trace_id}
```
- 参数: trace_id (轨迹ID)
- 返回: 详细的执行步骤和时间

## 目录结构

```
.
├── backend/                # 后端代码
│   ├── agents/            # Agent 组件
│   ├── utils/             # 工具类
│   ├── models/            # 模型组件
│   ├── api.py             # API 接口定义
│   └── main.py            # 主应用入口
├── frontend/              # 前端代码
│   └── app.py             # Streamlit 前端应用
├── uploads/               # 上传文件存储
├── knowledge_base/        # 知识库存储
├── .env                   # 环境配置
└── requirements.txt       # 依赖包列表
```

## 环境变量配置

在 `.env` 文件中配置如下变量：

```env
EMBEDDING_MODEL="Qwen/Qwen3-Embedding-4B"
RERANKER_MODEL="Qwen/Qwen3-Reranker-4B"
SILICONFLOW_API_KEY="your_api_key"
SILICONFLOW_API_BASE="https://api.siliconflow.cn/v1"

LLM_PROVIDER="api"
LLM_MODEL="deepseek-chat"
DEEPSEEK_API_KEY="your_api_key"
DEEPSEEK_API_BASE="https://api.deepseek.com/v1"

SERVER_HOST="localhost"
SERVER_PORT=8000
```

## 开发建议

1. 后端使用 FastAPI 框架，提供高性能的 API 接口
2. 前端使用 Streamlit 构建用户友好的交互界面
3. 所有 Agent 遵循统一的接口规范
4. 支持完整的执行轨迹追踪和系统监控
5. 响应格式标准化，便于前后端对接