import os
from typing import List, Dict, Any
from backend.utils.vector_store import VectorStore
from backend.utils.bm25_index import BM25Index
from backend.models.plugin_manager import PluginModelManager
from backend.utils.cache import embedding_cache
import numpy as np

# 设置 Hugging Face 缓存目录
os.environ['HF_HOME'] = 'D:/hf_cache'


class KnowledgeBuilderAgent:
    """知识库构建 Agent - 负责语义切片、向量化、入库、构建 BM25 索引

    这个 Agent 负责将文本内容处理成可检索的知识库，包括：
    1. 语义切片（将长文本分割为有意义的段落）
    2. 向量化（将文本转换为向量表示）
    3. 存储到向量数据库
    4. 构建 BM25 索引用于关键词检索"""

    def __init__(self):
        """初始化知识库构建 Agent"""
        self.name = "KnowledgeBuilderAgent"
        self.vector_store = VectorStore()
        self.bm25_index = BM25Index()

        # API 方式的 embedding 模型（由外部设置）
        self.api_embedding_model = None

        # 本地模型（可选，默认禁用）
        self.model = None
        load_local = os.environ.get('LOAD_LOCAL_EMBEDDING', 'false').lower() == 'true'

        if load_local:
            try:
                from sentence_transformers import SentenceTransformer
                self.model = SentenceTransformer('Qwen/Qwen3-Embedding-4B')
                print(f"[{self.name}] 本地模型加载成功")
            except Exception as e:
                print(f"[{self.name}] 本地模型加载失败: {e}")
        else:
            print(f"[{self.name}] 使用 API 方式 embedding")

    def set_embedding_model(self, model_name: str, config: Dict[str, Any] = None):
        """
        设置 API 方式的 embedding 模型

        参数:
            model_name (str): 模型名称，如 "qwen-embedding"
            config (Dict[str, Any]): 模型配置，包含 api_key, model_name, api_base 等
        """
        if config is None:
            config = {}

        from backend.models.plugins import QwenEmbeddingModel
        self.api_embedding_model = QwenEmbeddingModel(
            api_key=config.get("api_key", ""),
            model_name=config.get("model_name", "Qwen/Qwen3-Embedding-4B"),
            api_base=config.get("api_base", "https://api.siliconflow.cn/v1")
        )
        print(f"[{self.name}] 已配置 API embedding 模型: {model_name}")

    def _get_embedding(self, text: str) -> List[float]:
        """
        获取文本的向量嵌入

        优先使用 API embedding，其次使用本地模型，最后返回占位向量
        """
        # 尝试从缓存获取
        cache_key = f"embed:{text[:100]}"  # 使用前100字符作为key，避免过长
        cached = embedding_cache.get(cache_key)
        if cached is not None:
            return cached

        embedding = None

        # 优先使用 API embedding
        if self.api_embedding_model is not None:
            try:
                embedding = self.api_embedding_model.embed(text)
                if embedding and not all(v == 0.0 for v in embedding):
                    embedding_cache.set(cache_key, embedding)
                    return embedding
            except Exception as e:
                print(f"[{self.name}] API embedding 失败: {e}")

        # 使用本地模型
        if self.model is not None:
            try:
                embedding = self.model.encode(text).tolist()
                if embedding:
                    embedding_cache.set(cache_key, embedding)
                    return embedding
            except Exception as e:
                print(f"[{self.name}] 本地 embedding 失败: {e}")

        # 返回占位向量（1024 维，匹配 Qwen embedding 维度）
        print(f"[{self.name}] 无可用 embedding 模型，使用占位向量")
        return [0.0] * 1024

    def build(self, text_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        构建知识库

        参数:
            text_chunks (List[Dict[str, Any]]): 文本块列表

        返回:
            Dict[str, Any]: 构建结果
        """
        print(f"[{self.name}] 开始构建知识库，共 {len(text_chunks)} 个文本块")

        if not text_chunks:
            print(f"[{self.name}] 没有文本块需要处理")
            return {
                "status": "warning",
                "message": "没有可处理的文本内容",
                "vector_count": 0,
                "bm25_docs": 0
            }

        # 准备向量化的文档
        chunk_embeddings = []

        for i, chunk in enumerate(text_chunks):
            text = chunk.get("text", "")
            if not text or not text.strip():
                continue

            # 获取 embedding
            embedding = self._get_embedding(text)

            chunk_embeddings.append({
                "id": f"chunk_{i}",
                "text": text,
                "embedding": embedding,
                "source": chunk.get("source", "document"),
                "page": chunk.get("page", 0),
                "type": chunk.get("type", "text")
            })

        # 存储到向量数据库
        if chunk_embeddings:
            self.vector_store.add_documents(chunk_embeddings)
            print(f"[{self.name}] 已将 {len(chunk_embeddings)} 个文档切片存入向量数据库")

        # 构建 BM25 索引
        bm25_docs = []
        for chunk in text_chunks:
            text = chunk.get("text", "")
            if text and text.strip():
                bm25_docs.append({
                    "text": text,
                    "metadata": {
                        "source": chunk.get("source", "document"),
                        "page": chunk.get("page", 0),
                        "type": chunk.get("type", "text")
                    }
                })

        if bm25_docs:
            self.bm25_index.build_index(bm25_docs)
            print(f"[{self.name}] BM25 索引构建完成，共 {len(bm25_docs)} 个文档")

        return {
            "status": "success",
            "message": "知识库构建完成",
            "vector_count": len(chunk_embeddings),
            "bm25_docs": len(bm25_docs)
        }
