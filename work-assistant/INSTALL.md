# 工作助手项目环境搭建指南

## 项目依赖概述

根据你的多 Agent 协作系统设计方案，项目需要以下主要组件：

1. **后端框架**: FastAPI 0.115+
2. **前端框架**: Streamlit 1.40+
3. **OCR 引擎**: PaddleOCR 2.8+
4. **版式分析**: LayoutParser 0.3+
5. **Embedding 模型**: BAAI/bge-small-zh-v1.5
6. **向量数据库**: Chroma 0.5+
7. **BM25 实现**: rank-bm25 0.2+
8. **Reranker 模型**: BAAI/bge-reranker-v2-minicpm
9. **编排框架**: LangGraph 0.2+
10. **数据库**: SQLite 3.x
11. **LLM**: DeepSeek-V3 API 或 Qwen2.5-7B (Ollama)

## 环境搭建步骤

### 1. 虚拟环境准备

你已经拥有了虚拟环境 `.venv`，请确保在该环境中工作：

```bash
# 激活虚拟环境
.venv\\Scripts\\activate
```

### 2. 已安装的依赖

以下依赖已经在环境中存在：
- fastapi (版本 0.135.3)
- streamlit (版本 1.56.0)
- layoutparser (版本 0.3.4)
- chromadb (版本 1.5.7)
- rank-bm25 (版本 0.2.2)
- langgraph (版本 0.2.0)
- paddleocr (版本 3.4.1)
- 以及其他相关依赖

### 3. 需要安装的组件

#### 手动安装缺失的组件

```bash
# 安装模型相关库
pip install transformers

# 安装开发工具
pip install uvicorn[standard]
pip install python-dotenv

# 如果需要额外的功能模块
pip install pandas numpy
```

### 4. 模型下载配置

#### Embedding 模型 (BAAI/bge-small-zh-v1.5)
该模型会在应用启动时自动从 HuggingFace 下载：

```bash
# 确保安装了 transformers
pip install transformers
```

#### Reranker 模型 (BAAI/bge-reranker-v2-minicpm)
该模型也会在运行时自动下载：

```bash
# 同样需要 transformers
pip install transformers
```

### 5. LLM 配置方案

你有两种选择来配置 LLM：

#### 方案一：使用 DeepSeek-V3 API (推荐)
1. 在 DeepSeek 官网注册账户并获取 API 密钥
2. 将下面的内容添加到你的 `.env` 文件中：

```bash
# .env 文件内容 (使用 DeepSeek-V3)
MODEL_EMBEDDING="BAAI/bge-small-zh-v1.5"
MODEL_RERANKER="BAAI/bge-reranker-v2-minicpm"
LLM_PROVIDER="api"
LLM_MODEL="deepseek-chat"
API_KEY="your-deepseek-api-key-here"
API_BASE="https://api.deepseek.com/v1"
```

#### 方案二：使用 Ollama 运行本地模型
1. 安装 Ollama（用于运行本地模型）
   - 从 https://ollama.com/download 下载安装程序
   - 或者使用命令行安装：
   ```bash
   curl -fsSL https://ollama.com/install.sh | sh
   ```

2. 拉取 Qwen2.5-7B 模型：
```bash
ollama pull qwen2.5:7b
```

如果是使用 Ollama 方案，.env 文件应为：
```bash
# .env 文件内容 (使用 Ollama)
MODEL_EMBEDDING="BAAI/bge-small-zh-v1.5"
MODEL_RERANKER="BAAI/bge-reranker-v2-minicpm"
LLM_PROVIDER="ollama"
LLM_MODEL="qwen2.5:7b"
OLLAMA_HOST="http://localhost:11434"
```

### 6. 环境变量配置

创建一个 `.env` 文件来存储敏感配置：

```bash
# .env 文件内容 (使用 DeepSeek-V3 API)
MODEL_EMBEDDING="BAAI/bge-small-zh-v1.5"
MODEL_RERANKER="BAAI/bge-reranker-v2-minicpm"
LLM_PROVIDER="api"
LLM_MODEL="deepseek-chat"
API_KEY="your-deepseek-api-key-here"
API_BASE="https://api.deepseek.com/v1"
SERVER_HOST="localhost"
SERVER_PORT=8000
```

### 7. 项目结构

项目目录结构如下：

```
work-assistant/
├── backend/
│   └── main.py  # FastAPI 应用入口
├── frontend/
│   └── app.py   # Streamlit 前端应用入口
├── agents/
│   ├── __init__.py
│   ├── document_parser.py
│   ├── knowledge_builder.py
│   ├── task_router.py
│   ├── retriever.py
│   ├── relevance_judge.py
│   ├── synthesizer.py
│   └── fact_checker.py
├── models/
│   └── (模型文件将在此目录下)
├── requirements.txt
└── README.md
```

### 8. 快速运行示例

#### 启动后端服务：
```bash
# 在项目根目录下
uvicorn backend.main:app --reload
```

#### 启动前端服务：
```bash
# 在项目根目录下
streamlit run frontend/app.py
```

## 依赖组件清单

### 核心组件（已经安装）：
- `fastapi` (0.135.3)
- `streamlit` (1.56.0)
- `layoutparser` (0.3.4)
- `chromadb` (1.5.7)
- `rank-bm25` (0.2.2)
- `langgraph` (0.2.0)
- `paddleocr` (3.4.1)

### 需要安装的组件：
- `transformers` (用于模型下载)
- `uvicorn[standard]` (用于开发服务器)
- `python-dotenv` (用于环境变量管理)
- `pandas` (数据处理)
- `numpy` (数值计算)

### LLM 运行环境：
- **DeepSeek-V3 API** (如果选择API方案)
- 或者 **Ollama** (如果选择本地模型方案)

## 环境配置检查清单

在开始项目之前，请确保以下配置已完成：

- [ ] 虚拟环境已激活
- [ ] 所有必需的Python包已安装
- [ ] 模型依赖 (transformers) 已安装
- [ ] DeepSeek API密钥已配置 (如果使用API方案)
- [ ] 模型已下载或准备下载 (BAAI/bge-small-zh-v1.5, BAAI/bge-reranker-v2-minicpm)
- [ ] 环境变量已配置 
- [ ] 端口未被占用 (默认 8000)
- [ ] 防火墙设置正确 (如果需要外部访问)

## 常见问题解决

### 1. 编译环境问题
如果遇到编译错误，请安装 Microsoft C++ Build Tools 或 Visual Studio Community

### 2. 模型下载问题
如果模型下载失败，请检查网络连接，或准备离线模型文件

### 3. 版本冲突
如果遇到版本冲突，可以使用以下命令：
```bash
pip install --force-reinstall transformers
```

### 4. 内存不足
如果遇到内存问题，请在申请时使用小型模型或限制并发数

## 项目启动顺序

1. 确保虚拟环境激活
2. 执行 `pip install -r requirements.txt` (如果存在)
3. 启动 LLM 服务（如果使用 Ollama）
4. 启动后端服务：`uvicorn backend.main:app --reload`
5. 启动前端服务：`streamlit run frontend/app.py`