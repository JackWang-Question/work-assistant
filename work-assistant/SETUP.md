# 办公智能助手 - 环境配置指南

## 目录

- [系统要求](#系统要求)
- [快速开始](#快速开始)
- [详细安装步骤](#详细安装步骤)
- [依赖清单](#依赖清单)
- [API 配置](#api-配置)
- [启动项目](#启动项目)
- [Docker 部署](#docker-部署)
- [常见问题](#常见问题)

---

## 系统要求

| 组件 | 最低要求 | 推荐配置 |
|------|---------|---------|
| 操作系统 | Windows 10 / Linux / macOS | Windows 10+ / Ubuntu 20.04+ |
| Python | 3.10+ | 3.11.x |
| 内存 | 8GB | 16GB+ |
| 磁盘空间 | 5GB | 10GB+（含模型缓存） |

---

## 快速开始

```bash
# 1. 克隆/解压项目后，进入目录
cd work-assistant

# 2. 创建虚拟环境
python -m venv .venv

# 3. 激活虚拟环境
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# 4. 安装依赖
pip install -r requirements.txt

# 5. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入你的 API 密钥

# 6. 启动服务
uvicorn backend.main:app --reload --port 8000
```

---

## 详细安装步骤

### 1. Python 环境准备

```bash
# 检查 Python 版本
python --version
# 输出应为: Python 3.11.x

# 升级 pip
python -m pip install --upgrade pip
```

### 2. 创建虚拟环境

```bash
# 创建虚拟环境
python -m venv .venv

# 激活虚拟环境
# Windows CMD:
.venv\Scripts\activate.bat

# Windows PowerShell:
.venv\Scripts\Activate.ps1

# Linux/macOS:
source .venv/bin/activate
```

### 3. 安装依赖

```bash
# 安装所有依赖
pip install -r requirements.txt

# 如果安装缓慢，使用国内镜像
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 4. 配置环境变量

创建 `.env` 文件（参考 `.env.example`）：

```bash
# 复制示例文件
cp .env.example .env

# 编辑配置
notepad .env  # Windows
nano .env     # Linux/macOS
```

---

## 依赖清单

### 核心框架

| 包名 | 版本 | 用途 |
|------|------|------|
| fastapi | 0.136.0 | 后端 API 框架 |
| uvicorn | 0.45.0 | ASGI 服务器 |
| streamlit | 1.56.0 | 前端界面框架 |
| gradio | 6.13.0 | 替代前端界面 |

### AI/ML 相关

| 包名 | 版本 | 用途 |
|------|------|------|
| torch | 2.11.0 | 深度学习框架 |
| transformers | 5.6.2 | HuggingFace 模型库 |
| sentence-transformers | 5.4.1 | 句子嵌入模型 |
| chromadb | 1.5.8 | 向量数据库 |
| langgraph | 1.1.9 | Agent 编排框架 |
| langchain-core | 1.3.0 | LangChain 核心 |
| openai | 2.32.0 | OpenAI/兼容 API 客户端 |

### 文档处理

| 包名 | 版本 | 用途 |
|------|------|------|
| paddleocr | 3.5.0 | OCR 文字识别 |
| paddlex | 3.5.0 | PaddlePaddle 扩展 |
| pdfplumber | 0.11.9 | PDF 解析 |
| python-docx | 1.2.0 | Word 文档处理 |
| opencv-python | 4.10.0.84 | 图像处理 |

### 检索相关

| 包名 | 版本 | 用途 |
|------|------|------|
| rank-bm25 | 0.2.2 | BM25 检索算法 |
| nltk | 3.9.4 | 自然语言处理 |

### 工具库

| 包名 | 版本 | 用途 |
|------|------|------|
| pandas | 3.0.2 | 数据处理 |
| numpy | 2.4.4 | 数值计算 |
| python-dotenv | 1.2.2 | 环境变量管理 |
| requests | 2.33.1 | HTTP 请求 |
| pydantic | 2.13.3 | 数据验证 |
| python-multipart | 0.0.26 | 文件上传支持 |

### 完整 requirements.txt

```
# 核心 Web 框架
fastapi==0.136.0
uvicorn[standard]==0.45.0
starlette==1.0.0
streamlit==1.56.0
gradio==6.13.0

# AI/ML 核心
torch==2.11.0
transformers==5.6.2
sentence-transformers==5.4.1
tokenizers==0.22.2

# 向量数据库与检索
chromadb==1.5.8
rank-bm25==0.2.2

# LangChain 生态
langgraph==1.1.9
langchain-core==1.3.0
langsmith==0.7.33

# API 客户端
openai==2.32.0
httpx==0.28.1
requests==2.33.1

# 文档处理
paddleocr==3.5.0
pdfplumber==0.11.9
pdfminer.six==20251230
python-docx==1.2.0
pdf2image==1.17.0
opencv-python==4.10.0.84
pillow==12.2.0

# 数据处理
pandas==3.0.2
numpy==2.4.4
scipy==1.17.1
scikit-learn==1.8.0

# NLP 工具
nltk==3.9.4

# 配置与工具
python-dotenv==1.2.2
pydantic==2.13.3
pydantic-settings==2.14.0
python-multipart==0.0.26
GitPython==3.1.46
rich==15.0.0
colorlog==6.10.1

# 可观测性
opentelemetry-api==1.41.0
opentelemetry-sdk==1.41.0

# 其他依赖
certifi>=2024.0.0
charset-normalizer>=3.0.0
idna>=3.0
urllib3>=2.0
tqdm>=4.60.0
filelock>=3.0.0
fsspec>=2024.0.0
packaging>=24.0
typing_extensions>=4.0.0
```

---

## API 配置

### DeepSeek API（LLM 模型）

1. 访问 [DeepSeek 官网](https://platform.deepseek.com/) 注册账户
2. 进入 [API Keys 页面](https://platform.deepseek.com/api_keys) 创建密钥
3. 配置 `.env`:

```bash
LLM_PROVIDER="api"
LLM_MODEL="deepseek-chat"
DEEPSEEK_API_KEY="sk-xxxxxxxxxxxxxxxx"
DEEPSEEK_API_BASE="https://api.deepseek.com/v1"
```

### SiliconFlow API（Embedding + Reranker）

1. 访问 [SiliconFlow](https://cloud.siliconflow.cn/) 注册账户
2. 进入账户设置获取 API Key
3. 配置 `.env`:

```bash
EMBEDDING_MODEL="Qwen/Qwen3-Embedding-4B"
RERANKER_MODEL="Qwen/Qwen3-Reranker-4B"
SILICONFLOW_API_KEY="sk-xxxxxxxxxxxxxxxx"
SILICONFLOW_API_BASE="https://api.siliconflow.cn/v1"
```

### Claude API（可选）

如需使用 Claude 作为 LLM：

1. 访问 [Anthropic Console](https://console.anthropic.com/) 注册
2. 创建 API Key
3. 配置 `.env`:

```bash
LLM_PROVIDER="claude"
LLM_MODEL="claude-sonnet-4-6"
ANTHROPIC_API_KEY="sk-ant-xxxxxxxxxxxxxxxx"
ANTHROPIC_API_BASE="https://api.anthropic.com/v1"
```

### Ollama 本地模型（可选）

1. 下载安装 [Ollama](https://ollama.ai/)
2. 拉取模型：

```bash
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
```

3. 配置 `.env`:

```bash
LLM_PROVIDER="ollama"
LLM_MODEL="qwen2.5:7b"
OLLAMA_HOST="http://localhost:11434"
```

---

## 启动项目

### 开发模式

```bash
# 确保虚拟环境已激活
.venv\Scripts\activate  # Windows

# 启动后端（端口 8000）
uvicorn backend.main:app --reload --port 8000

# 新开终端，启动前端（端口 8501）
streamlit run frontend/app.py

# 或使用 Gradio 前端
python frontend/app_gradio.py
```

### 生产模式

```bash
# 后端（多 worker）
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 4

# 前端
streamlit run frontend/app.py --server.port 8501 --server.address 0.0.0.0
```

### 使用启动脚本

```bash
# Windows
start.bat

# Linux/macOS
./start.sh
```

---

## Docker 部署

### 构建镜像

```bash
# 构建所有服务
docker-compose build

# 或单独构建
docker build -t work-assistant-backend -f Dockerfile .
docker build -t work-assistant-frontend -f Dockerfile.frontend .
```

### 启动服务

```bash
# 启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

### 访问服务

- 后端 API: http://localhost:8000
- API 文档: http://localhost:8000/docs
- 前端界面: http://localhost:8501

---

## 常见问题

### 1. PaddleOCR 安装失败

```bash
# Windows 需要安装 Visual C++ Build Tools
# 下载: https://visualstudio.microsoft.com/visual-cpp-build-tools/

# 或使用预编译包
pip install paddlepaddle -i https://mirror.baidu.com/pypi/simple
pip install paddleocr
```

### 2. PyTorch 安装问题

```bash
# GPU 版本（CUDA 11.8）
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# CPU 版本
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu
```

### 3. HuggingFace 模型下载慢

```bash
# 设置镜像
export HF_ENDPOINT=https://hf-mirror.com  # Linux/macOS
set HF_ENDPOINT=https://hf-mirror.com     # Windows

# 或在代码中设置
os.environ['HF_HOME'] = 'D:/hf_cache'  # 本地缓存目录
```

### 4. 端口被占用

```bash
# Windows 查看端口占用
netstat -ano | findstr :8000

# 结束进程
taskkill /PID <进程ID> /F

# Linux/macOS
lsof -i :8000
kill -9 <PID>
```

### 5. 依赖版本冲突

```bash
# 创建全新环境
python -m venv .venv_new
.venv_new\Scripts\activate
pip install -r requirements.txt
```

---

## 环境变量完整示例

```bash
# .env 文件完整示例

# ============ 模型配置 ============
# Embedding 模型
EMBEDDING_MODEL="Qwen/Qwen3-Embedding-4B"

# Reranker 模型
RERANKER_MODEL="Qwen/Qwen3-Reranker-4B"

# ============ API 密钥 ============
# SiliconFlow (Embedding + Reranker)
SILICONFLOW_API_KEY="sk-xxxxxxxxxxxxxxxx"
SILICONFLOW_API_BASE="https://api.siliconflow.cn/v1"

# DeepSeek (LLM)
LLM_PROVIDER="api"
LLM_MODEL="deepseek-chat"
DEEPSEEK_API_KEY="sk-xxxxxxxxxxxxxxxx"
DEEPSEEK_API_BASE="https://api.deepseek.com/v1"

# Claude (可选)
# ANTHROPIC_API_KEY="sk-ant-xxxxxxxxxxxxxxxx"

# ============ 服务器配置 ============
SERVER_HOST="localhost"
SERVER_PORT=8080

# ============ 日志配置 ============
LOG_LEVEL="INFO"
LOG_FORMAT="json"

# ============ 缓存配置 ============
HF_HOME="D:/hf_cache"
```

---

## 迁移到新机器

### 打包源码（推荐）

```bash
# 排除虚拟环境和缓存，只打包源码
tar --exclude='.venv' --exclude='__pycache__' --exclude='.cache' \
    --exclude='.git' --exclude='*.pyc' --exclude='logs/*' \
    -czvf work-assistant.tar.gz -C /path/to/study work-assistant
```

### 在新机器恢复

```bash
# 解压
tar -xzvf work-assistant.tar.gz

# 创建虚拟环境并安装依赖
cd work-assistant
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入 API 密钥

# 启动
uvicorn backend.main:app --reload
```

---

## 检查清单

部署前请确认：

- [ ] Python 3.10+ 已安装
- [ ] 虚拟环境已创建并激活
- [ ] 所有依赖已安装 (`pip install -r requirements.txt`)
- [ ] `.env` 文件已配置
- [ ] DeepSeek API Key 已填入
- [ ] SiliconFlow API Key 已填入
- [ ] 端口 8000、8501 未被占用
- [ ] 防火墙允许相关端口（如需外部访问）

---

*文档更新时间: 2026-04-27*
