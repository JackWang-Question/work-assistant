import os
import sys
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Setup structured logging first
from backend.utils.logging_config import init_default_logging, get_logger, Loggers
init_default_logging()
logger = get_logger(Loggers.API)

# Set environment variables early
os.environ['HF_HOME'] = 'D:/hf_cache'

# Ensure all data directories exist
from backend.config.paths import ensure_data_dirs
ensure_data_dirs()

# Initialize the app early to catch basic issues
app = FastAPI(
    title="办公智能助手",
    description="基于多 Agent 协作的文档问答系统",
    version="1.0.0"
)

# Add CORS middleware early
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logger.info("Starting Work Assistant backend initialization...")

try:
    # Import modules with proper error handling
    logger.info("Importing backend modules...")

    # Import various modules with error handling
    from backend.agents.document_parser import DocumentParserAgent
    from backend.agents.knowledge_builder import KnowledgeBuilderAgent
    from backend.agents.task_router import TaskRouterAgent
    from backend.agents.retriever import RetrieverAgent
    from backend.agents.relevance_judge import RelevanceJudgeAgent
    from backend.agents.synthesizer import SynthesizerAgent
    from backend.agents.fact_checker import FactCheckerAgent
    from backend.utils.file_handler import FileHandler
    from backend.utils.vector_store import VectorStore
    from backend.utils.bm25_index import BM25Index

    # Initialize system components
    logger.info("Initializing system components...")
    document_parser = DocumentParserAgent()
    knowledge_builder = KnowledgeBuilderAgent()
    task_router = TaskRouterAgent()
    retriever = RetrieverAgent()
    relevance_judge = RelevanceJudgeAgent()
    synthesizer = SynthesizerAgent()
    fact_checker = FactCheckerAgent()
    file_handler = FileHandler()
    vector_store = VectorStore()
    bm25_index = BM25Index()

    logger.info("System components initialized successfully")

    # Use environment variables for model configuration
    from dotenv import load_dotenv
    load_dotenv()

    # Configure model plugins
    logger.info("Configuring model plugins...")

    # DeepSeek LLM 模型
    try:
        synthesizer.set_llm_model("deepseek-chat", {
            "api_key": os.getenv("DEEPSEEK_API_KEY"),
            "model_name": os.getenv("LLM_MODEL", "deepseek-chat"),
            "api_base": os.getenv("DEEPSEEK_API_BASE")
        })
        logger.info("已配置 DeepSeek LLM 模型")
    except Exception as e:
        logger.error(f"配置 DeepSeek LLM 模型失败: {e}")
        # Don't exit on model config errors to maintain basic functionality

    # Qwen 嵌入模型 (用于检索)
    try:
        retriever.set_embedding_model("qwen-embedding", {
            "api_key": os.getenv("SILICONFLOW_API_KEY"),
            "model_name": os.getenv("EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-4B"),
            "api_base": os.getenv("SILICONFLOW_API_BASE")
        })
        logger.info("已配置 Qwen 嵌入模型 (retriever)")
    except Exception as e:
        logger.error(f"配置 Qwen 嵌入模型失败: {e}")

    # Qwen 嵌入模型 (用于知识库构建)
    try:
        knowledge_builder.set_embedding_model("qwen-embedding", {
            "api_key": os.getenv("SILICONFLOW_API_KEY"),
            "model_name": os.getenv("EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-4B"),
            "api_base": os.getenv("SILICONFLOW_API_BASE")
        })
        logger.info("已配置 Qwen 嵌入模型 (knowledge_builder)")
    except Exception as e:
        logger.error(f"配置 Qwen 嵌入模型失败: {e}")

    # Qwen 重排序模型
    try:
        retriever.set_reranker_model("qwen-reranker", {
            "api_key": os.getenv("SILICONFLOW_API_KEY"),
            "model_name": os.getenv("RERANKER_MODEL", "Qwen/Qwen3-Reranker-4B"),
            "api_base": os.getenv("SILICONFLOW_API_BASE")
        })
        logger.info("已配置 Qwen 重排序模型")
    except Exception as e:
        logger.error(f"配置 Qwen 重排序模型失败: {e}")

    # Import API routes
    from backend.api import router as api_router

    # Register API routes (router 已有 /api/v1 前缀)
    app.include_router(api_router)

except Exception as e:
    logger.error(f"Critical initialization error: {e}")
    import traceback
    traceback.print_exc()
    # Don't exit here to allow graceful degradation
    logger.info("Application will start without all components (graceful degradation)")

@app.get("/")
async def root():
    return {"message": "办公智能助手 API 服务运行中"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

# Add a simple test endpoint to verify everything is working
@app.get("/test")
async def test():
    return {"status": "backend is running", "version": "1.0.0"}

if __name__ == "__main__":
    import uvicorn
    logger.info("Starting Uvicorn server...")
    uvicorn.run(app, host="127.0.0.1", port=8000)

