#!/bin/bash

echo "========================================"
echo "  办公智能助手 启动脚本"
echo "========================================"
echo

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 检查虚拟环境
if [ ! -d ".venv" ]; then
    echo -e "${YELLOW}[警告] 未找到虚拟环境，正在创建...${NC}"
    python3 -m venv .venv
    if [ $? -ne 0 ]; then
        echo -e "${RED}[错误] 创建虚拟环境失败${NC}"
        exit 1
    fi
fi

# 激活虚拟环境
source .venv/bin/activate

# 检查依赖
echo -e "${GREEN}[检查] 正在检查依赖...${NC}"
if ! pip show fastapi > /dev/null 2>&1; then
    echo -e "${YELLOW}[安装] 正在安装依赖...${NC}"
    pip install -r requirements.txt
    if [ $? -ne 0 ]; then
        echo -e "${RED}[错误] 依赖安装失败${NC}"
        exit 1
    fi
fi

# 检查环境变量
if [ ! -f ".env" ]; then
    echo -e "${YELLOW}[警告] 未找到 .env 文件，请确保已配置环境变量${NC}"
fi

# 创建必要目录
mkdir -p logs uploads .cache

# 启动函数
cleanup() {
    echo -e "\n${YELLOW}[停止] 正在停止服务...${NC}"
    kill $BACKEND_PID $FRONTEND_PID 2>/dev/null
    exit 0
}

trap cleanup SIGINT SIGTERM

echo
echo -e "${GREEN}[启动] 正在启动后端服务...${NC}"
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

echo -e "${GREEN}[等待] 等待后端启动...${NC}"
sleep 5

echo -e "${GREEN}[启动] 正在启动前端服务...${NC}"
streamlit run frontend/app.py &
FRONTEND_PID=$!

echo
echo "========================================"
echo "  服务已启动:"
echo "  - 前端界面: http://localhost:8501"
echo "  - API 文档: http://localhost:8000/docs"
echo "  - 健康检查: http://localhost:8000/health"
echo "========================================"
echo
echo -e "${YELLOW}按 Ctrl+C 停止所有服务${NC}"

# 等待子进程
wait
