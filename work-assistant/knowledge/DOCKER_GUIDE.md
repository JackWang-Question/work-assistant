# Docker 部署指南

> 本文档详细说明办公智能助手的 Docker 容器化部署方案。

---

## 目录

1. [Docker 概述](#1-docker-概述)
2. [项目 Docker 架构](#2-项目-docker-架构)
3. [Dockerfile 详解](#3-dockerfile-详解)
4. [Docker Compose 配置](#4-docker-compose-配置)
5. [部署操作指南](#5-部署操作指南)
6. [数据卷管理](#6-数据卷管理)
7. [常见问题与解决](#7-常见问题与解决)

---

## 1. Docker 概述

### 1.1 什么是 Docker？

Docker 是一个开源的容器化平台，它可以将应用程序及其依赖打包到一个轻量级、可移植的容器中。

**核心概念**：

| 概念 | 说明 |
|------|------|
| **镜像 (Image)** | 应用的只读模板，包含代码、运行时、库、配置等 |
| **容器 (Container)** | 镜像的运行实例，相互隔离的进程 |
| **Dockerfile** | 构建镜像的文本文件，包含一系列指令 |
| **Docker Compose** | 多容器应用的编排工具，使用 YAML 文件配置 |

### 1.2 为什么使用 Docker？

```
传统部署                          Docker 部署
┌─────────────────┐              ┌─────────────────┐
│    应用程序     │              │    容器         │
│  ┌───────────┐  │              │  ┌───────────┐  │
│  │  依赖库   │  │              │  │ 应用+依赖  │  │
│  └───────────┘  │              │  └───────────┘  │
│  ┌───────────┐  │              │       ↓         │
│  │  配置文件 │  │              │   任何环境      │
│  └───────────┘  │              │   一致运行      │
│  ┌───────────┐  │              └─────────────────┘
│  │  运行环境 │  │
│  └───────────┘  │
│     物理服务器   │
└─────────────────┘

问题：环境不一致、配置繁琐        优势：一次构建、到处运行
```

**优势**：

| 优势 | 说明 |
|------|------|
| **一致性** | 开发、测试、生产环境完全一致 |
| **隔离性** | 容器之间相互隔离，互不影响 |
| **可移植** | 可以在任何支持 Docker 的系统上运行 |
| **版本控制** | 镜像可以打标签，方便回滚 |
| **快速部署** | 秒级启动，比虚拟机快得多 |

---

## 2. 项目 Docker 架构

### 2.1 架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                     Docker Host                                  │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │              work-assistant-network                        │  │
│  │  ┌─────────────────────┐    ┌─────────────────────┐       │  │
│  │  │   backend 容器       │    │   frontend 容器     │       │  │
│  │  │  ┌───────────────┐  │    │  ┌───────────────┐  │       │  │
│  │  │  │  FastAPI      │  │    │  │  Streamlit    │  │       │  │
│  │  │  │  :8000        │◄─┼────┤  │  :8501        │  │       │  │
│  │  │  └───────────────┘  │    │  └───────────────┘  │       │  │
│  │  │  /logs /uploads     │    │  API_BASE_URL=     │       │  │
│  │  │  /db               │    │  http://backend:8000│       │  │
│  │  └─────────────────────┘    └─────────────────────┘       │  │
│  │           │                            │                  │  │
│  └───────────┼────────────────────────────┼──────────────────┘  │
│              │                            │                     │
│              ▼                            ▼                     │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    数据卷 (Volumes)                      │   │
│  │  ./logs  ./uploads  ./db  ./chroma_db                   │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────────────────────────────┐
│                        外部访问                                  │
│            http://localhost:8000 (后端 API)                     │
│            http://localhost:8501 (前端界面)                     │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 服务说明

| 服务 | 容器名 | 端口 | 说明 |
|------|--------|------|------|
| **backend** | work-assistant-backend | 8000:8000 | FastAPI 后端服务 |
| **frontend** | work-assistant-frontend | 8501:8501 | Streamlit 前端界面 |

### 2.3 网络配置

```yaml
networks:
  default:
    name: work-assistant-network
```

- 两个容器在同一个自定义网络 `work-assistant-network` 中
- 容器可以通过服务名（`backend`、`frontend`）互相访问
- 前端容器通过 `http://backend:8000` 访问后端 API

---

## 3. Dockerfile 详解

### 3.1 后端 Dockerfile

**文件位置**: `Dockerfile`

```dockerfile
# 基础镜像：Python 3.11 精简版
FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 设置环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \    # 不生成 .pyc 文件
    PYTHONUNBUFFERED=1 \            # 日志直接输出，不缓冲
    PYTHONPATH=/app \               # Python 模块搜索路径
    LOG_LEVEL=INFO \                # 日志级别
    LOG_FORMAT=json                 # 日志格式

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \               # 编译工具（某些 Python 包需要）
    && rm -rf /var/lib/apt/lists/*  # 清理 apt 缓存，减小镜像大小

# 复制依赖文件
COPY requirements.txt .

# 安装 Python 依赖
RUN pip install --no-cache-dir -r requirements.txt

# 复制应用代码
COPY backend/ ./backend/
COPY frontend/ ./frontend/

# 创建必要的目录
RUN mkdir -p logs uploads .cache chroma_db

# 暴露端口（文档说明用，实际端口映射在 docker-compose 中配置）
EXPOSE 8000 8501

# 健康检查：每 30 秒检查一次服务是否正常
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# 默认命令：启动后端服务
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**指令详解**：

| 指令 | 说明 |
|------|------|
| `FROM` | 指定基础镜像，`slim` 变体体积更小 |
| `WORKDIR` | 设置工作目录，后续指令都在此目录执行 |
| `ENV` | 设置环境变量，运行时仍然有效 |
| `RUN` | 构建时执行的命令，用于安装依赖 |
| `COPY` | 复制文件到镜像中 |
| `EXPOSE` | 声明容器监听的端口 |
| `HEALTHCHECK` | 定义健康检查命令 |
| `CMD` | 容器启动时执行的默认命令 |

### 3.2 前端 Dockerfile

**文件位置**: `Dockerfile.frontend`

```dockerfile
# 基础镜像：Python 3.11 精简版
FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 设置环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 复制依赖文件
COPY requirements.txt .

# 安装 Python 依赖
RUN pip install --no-cache-dir -r requirements.txt

# 只复制前端代码（不需要后端代码）
COPY frontend/ ./frontend/

# 暴露端口
EXPOSE 8501

# 启动 Streamlit 服务
CMD ["streamlit", "run", "frontend/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

**为什么需要单独的前端 Dockerfile？**

```
┌─────────────────────────────────────────────────────────────────┐
│                     单 Dockerfile 问题                           │
├─────────────────────────────────────────────────────────────────┤
│  问题1: 一个容器运行两个服务，不符合容器化最佳实践                  │
│  问题2: 镜像体积大（包含所有依赖）                                 │
│  问题3: 无法独立扩展前端或后端                                     │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                     双 Dockerfile 优势                           │
├─────────────────────────────────────────────────────────────────┤
│  优势1: 每个容器只运行一个服务，职责单一                           │
│  优势2: 前端镜像更小（不需要后端依赖）                             │
│  优势3: 可以独立部署、扩展、更新前端或后端                         │
└─────────────────────────────────────────────────────────────────┘
```

### 3.3 镜像分层原理

```
Docker 镜像是分层的，每条指令创建一层：

┌─────────────────────────────────────────┐
│  Layer 6: CMD (启动命令)                 │  ← 最上层（可读可写）
├─────────────────────────────────────────┤
│  Layer 5: 创建目录                       │
├─────────────────────────────────────────┤
│  Layer 4: COPY backend/ frontend/       │
├─────────────────────────────────────────┤
│  Layer 3: pip install                   │
├─────────────────────────────────────────┤
│  Layer 2: COPY requirements.txt         │
├─────────────────────────────────────────┤
│  Layer 1: apt-get install               │
├─────────────────────────────────────────┤
│  Layer 0: FROM python:3.11-slim         │  ← 基础镜像（只读）
└─────────────────────────────────────────┘

优化原则：
1. 变化少的指令放前面（利用缓存）
2. 变化多的指令放后面
3. 合并多条 RUN 指令减少层数
```

---

## 4. Docker Compose 配置

### 4.1 完整配置文件

**文件位置**: `docker-compose.yml`

```yaml
version: '3.8'

services:
  # 后端服务
  backend:
    build:
      context: .              # 构建上下文：当前目录
      dockerfile: Dockerfile  # 使用的 Dockerfile
    container_name: work-assistant-backend
    ports:
      - "8000:8000"           # 端口映射：主机:容器
    environment:
      - DEEPSEEK_API_KEY=${DEEPSEEK_API_KEY}
      - SILICONFLOW_API_KEY=${SILICONFLOW_API_KEY}
      - LOG_LEVEL=${LOG_LEVEL:-INFO}
      - LOG_FORMAT=${LOG_FORMAT:-json}
    volumes:
      - ./logs:/app/logs          # 日志目录
      - ./uploads:/app/uploads    # 上传文件目录
      - ./db:/app/db              # 数据库目录
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s              # 检查间隔
      timeout: 10s               # 超时时间
      retries: 3                 # 重试次数
    restart: unless-stopped      # 重启策略

  # 前端服务
  frontend:
    build:
      context: .
      dockerfile: Dockerfile.frontend
    container_name: work-assistant-frontend
    ports:
      - "8501:8501"
    environment:
      - API_BASE_URL=http://backend:8000/api/v1  # 后端地址
    depends_on:
      - backend                 # 依赖后端服务
    restart: unless-stopped

# 网络配置
networks:
  default:
    name: work-assistant-network
```

### 4.2 配置项详解

**build 配置**：

```yaml
build:
  context: .              # 构建上下文路径
  dockerfile: Dockerfile  # Dockerfile 文件名
  args:                   # 构建参数（可选）
    - VERSION=1.0.0
```

**ports 端口映射**：

```yaml
ports:
  - "8000:8000"   # 格式: "主机端口:容器端口"
  - "127.0.0.1:8000:8000"  # 限制只监听本地
```

**environment 环境变量**：

```yaml
environment:
  - KEY=VALUE                    # 直接设置
  - KEY=${ENV_VAR}               # 从宿主机环境变量读取
  - KEY=${ENV_VAR:-default}      # 带默认值
```

**volumes 数据卷**：

```yaml
volumes:
  - ./logs:/app/logs        # 相对路径: ./主机路径:容器路径
  - /host/path:/container   # 绝对路径
  - volume_name:/container  # 命名卷
```

**depends_on 依赖关系**：

```yaml
depends_on:
  - backend            # frontend 会在 backend 启动后才启动
```

**restart 重启策略**：

| 值 | 说明 |
|------|------|
| `no` | 不自动重启（默认） |
| `always` | 总是重启 |
| `on-failure` | 仅当容器异常退出时重启 |
| `unless-stopped` | 除非手动停止，否则总是重启 |

**healthcheck 健康检查**：

```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
  interval: 30s      # 每 30 秒检查一次
  timeout: 10s       # 超时 10 秒
  retries: 3         # 连续 3 次失败才标记为不健康
  start_period: 5s   # 容器启动后 5 秒才开始检查
```

---

## 5. 部署操作指南

### 5.1 环境准备

**安装 Docker**：

```bash
# Ubuntu/Debian
sudo apt-get update
sudo apt-get install docker.io docker-compose

# CentOS/RHEL
sudo yum install docker docker-compose

# Windows/macOS
# 下载安装 Docker Desktop: https://www.docker.com/products/docker-desktop
```

**验证安装**：

```bash
docker --version
docker-compose --version
```

### 5.2 部署步骤

**步骤 1：准备配置文件**

```bash
# 创建环境变量文件
cat > .env << EOF
DEEPSEEK_API_KEY=your_deepseek_api_key
SILICONFLOW_API_KEY=your_siliconflow_api_key
LOG_LEVEL=INFO
LOG_FORMAT=json
EOF
```

**步骤 2：构建镜像**

```bash
# 构建所有服务的镜像
docker-compose build

# 或者单独构建
docker-compose build backend
docker-compose build frontend
```

**步骤 3：启动服务**

```bash
# 启动所有服务（后台运行）
docker-compose up -d

# 启动并查看日志
docker-compose up

# 只启动后端
docker-compose up -d backend
```

**步骤 4：验证服务**

```bash
# 查看运行状态
docker-compose ps

# 查看日志
docker-compose logs -f

# 查看特定服务日志
docker-compose logs -f backend

# 测试 API
curl http://localhost:8000/health
```

**步骤 5：停止服务**

```bash
# 停止所有服务
docker-compose down

# 停止并删除数据卷
docker-compose down -v

# 停止特定服务
docker-compose stop backend
```

### 5.3 常用命令速查

```bash
# ========== 容器管理 ==========
docker-compose up -d              # 启动所有服务
docker-compose down               # 停止所有服务
docker-compose restart            # 重启所有服务
docker-compose ps                 # 查看服务状态
docker-compose top                # 查看容器进程

# ========== 日志查看 ==========
docker-compose logs               # 查看所有日志
docker-compose logs -f            # 实时查看日志
docker-compose logs --tail=100    # 查看最近 100 行日志
docker-compose logs backend       # 查看后端日志

# ========== 进入容器 ==========
docker-compose exec backend bash  # 进入后端容器
docker-compose exec frontend bash # 进入前端容器

# ========== 镜像管理 ==========
docker-compose build              # 构建镜像
docker-compose build --no-cache   # 不使用缓存构建
docker images                      # 查看本地镜像
docker rmi <image_id>             # 删除镜像

# ========== 清理 ==========
docker-compose down               # 停止并删除容器
docker-compose down -v            # 同时删除数据卷
docker system prune               # 清理所有未使用的资源
```

---

## 6. 数据卷管理

### 6.1 数据卷配置

```yaml
volumes:
  - ./logs:/app/logs           # 日志文件
  - ./uploads:/app/uploads     # 上传的文件
  - ./db:/app/db               # 数据库文件
```

### 6.2 数据持久化原理

```
┌─────────────────────────────────────────────────────────────────┐
│                        宿主机                                    │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐                         │
│  │  logs/  │  │uploads/ │  │   db/   │                         │
│  └────┬────┘  └────┬────┘  └────┬────┘                         │
│       │            │            │                               │
│       │    数据卷挂载            │                               │
│       │            │            │                               │
│  ┌────┴────┐  ┌────┴────┐  ┌────┴────┐                         │
│  │  logs/  │  │uploads/ │  │   db/   │                         │
│  └─────────┘  └─────────┘  └─────────┘                         │
│                      容器                                       │
└─────────────────────────────────────────────────────────────────┘

特点：
1. 容器删除后，宿主机数据仍然保留
2. 宿主机和容器实时同步
3. 可以直接在宿主机查看/修改数据
```

### 6.3 备份与恢复

**备份数据**：

```bash
# 备份整个 db 目录
tar -czvf backup_$(date +%Y%m%d).tar.gz db/ uploads/

# 备份特定容器数据
docker run --rm \
  -v work-assistant_db:/data \
  -v $(pwd):/backup \
  alpine tar -czvf /backup/db_backup.tar.gz /data
```

**恢复数据**：

```bash
# 解压备份文件
tar -xzvf backup_20260426.tar.gz

# 或者使用 Docker 卷恢复
docker run --rm \
  -v work-assistant_db:/data \
  -v $(pwd):/backup \
  alpine tar -xzvf /backup/db_backup.tar.gz -C /
```

---

## 7. 常见问题与解决

### 7.1 端口占用

**问题**：
```
Error: bind: address already in use
```

**解决**：
```bash
# 查看端口占用
lsof -i :8000        # Linux/macOS
netstat -ano | findstr :8000  # Windows

# 修改 docker-compose.yml 中的端口映射
ports:
  - "8001:8000"  # 使用其他主机端口
```

### 7.2 镜像构建失败

**问题**：
```
ERROR: Could not find a version that satisfies the requirement
```

**解决**：
```bash
# 检查 requirements.txt
cat requirements.txt

# 使用国内镜像源
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

**在 Dockerfile 中添加镜像源**：

```dockerfile
RUN pip install --no-cache-dir -r requirements.txt \
    -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 7.3 容器内存不足

**问题**：
```
MemoryError: Unable to allocate array
```

**解决**：

```yaml
# 在 docker-compose.yml 中限制内存
services:
  backend:
    deploy:
      resources:
        limits:
          memory: 4G
        reservations:
          memory: 2G
```

### 7.4 容器无法访问外网

**问题**：API 调用超时

**解决**：

```bash
# 检查容器网络
docker-compose exec backend ping api.deepseek.com

# 使用宿主机网络模式
services:
  backend:
    network_mode: host
```

### 7.5 数据卷权限问题

**问题**：
```
PermissionError: [Errno 13] Permission denied
```

**解决**：

```bash
# 修改目录权限
chmod -R 755 logs/ uploads/ db/

# 或者在 Dockerfile 中指定用户
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser
```

### 7.6 健康检查失败

**问题**：容器状态显示 unhealthy

**解决**：

```bash
# 查看健康检查日志
docker inspect --format='{{json .State.Health}}' work-assistant-backend | jq

# 检查服务是否正常
docker-compose exec backend curl http://localhost:8000/health

# 临时禁用健康检查（调试用）
healthcheck:
  disable: true
```

---

## 8. 生产环境建议

### 8.1 安全加固

```yaml
# docker-compose.yml 安全配置
services:
  backend:
    # 以非 root 用户运行
    user: "1000:1000"
    
    # 只读根文件系统
    read_only: true
    
    # 限制能力
    cap_drop:
      - ALL
    cap_add:
      - NET_BIND_SERVICE
    
    # 禁止特权
    privileged: false
    
    # 资源限制
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
```

### 8.2 日志管理

```yaml
services:
  backend:
    logging:
      driver: "json-file"
      options:
        max-size: "10m"    # 单个日志文件最大 10MB
        max-file: "3"      # 保留 3 个日志文件
```

### 8.3 多环境配置

```
项目目录/
├── docker-compose.yml           # 基础配置
├── docker-compose.override.yml  # 开发环境覆盖配置
├── docker-compose.prod.yml      # 生产环境配置
└── docker-compose.staging.yml   # 测试环境配置
```

```bash
# 开发环境（自动加载 override）
docker-compose up -d

# 生产环境
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

---

## 附录：参考资源

- [Docker 官方文档](https://docs.docker.com/)
- [Docker Compose 文档](https://docs.docker.com/compose/)
- [Dockerfile 最佳实践](https://docs.docker.com/develop/develop-images/dockerfile_best-practices/)
- [Docker Hub](https://hub.docker.com/)

---

> **文档生成时间**: 2026-04-26
