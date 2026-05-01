from typing import List, Dict, Any
from backend.utils.vector_store import VectorStore
from backend.utils.bm25_index import BM25Index
from backend.models.plugin_manager import PluginModelManager
from backend.models.model_interface import EmbeddingModel
from backend.utils.cache import vector_cache, embedding_cache, cached

import numpy as np


class RetrieverAgent:
    """
    检索 Agent - 负责混合检索（向量 + BM25）召回候选切片

    在 RAG（检索增强生成）系统中，本 Agent 扮演“信息搜集者”的角色。
    它综合使用两种互补的检索策略：
    1. 向量检索（语义相似性）：擅长捕捉同义表述，召回语义相关的文本。
    2. BM25 检索（关键词匹配）：擅长精确匹配专有名词、数字、代码片段。

    通过混合检索，本 Agent 能够弥补单一检索方式的短板，提高最终答案的召回率和准确性。

    主要依赖：
        - VectorStore：基于 ChromaDB 的向量存储与检索模块。
        - BM25Index：基于 rank_bm25 的关键词检索模块。
        - PluginModelManager：插件化模型管理器，用于动态加载嵌入模型。
        - EmbeddingModel：嵌入模型的抽象接口，具体实现由插件提供。
    """

    def __init__(self):
        """初始化检索 Agent

        功能：
            1. 设置 Agent 的名称标识符。
            2. 实例化向量存储模块（VectorStore）。
            3. 实例化 BM25 索引模块（BM25Index）。
            4. 实例化插件模型管理器（PluginModelManager）。
            5. 将嵌入模型初始化为 None（需要外部调用 set_embedding_model 进行设置）。
        """
        self.name = "RetrieverAgent"
        self.vector_store = VectorStore()
        self.bm25_index = BM25Index()
        self.model_manager = PluginModelManager()
        self.embedding_model = None

    def set_embedding_model(self, model_name: str, config: Dict[str, Any] = None):
        """
        设置嵌入模型

        该方法负责加载指定的嵌入模型，使 Agent 具备将文本转换为向量的能力。
        模型采用插件化架构管理，支持 HuggingFace、OpenAI 等多种后端。

        参数：
            model_name (str): 模型名称，例如 "huggingface" 或 "openai"。
            config (Dict[str, Any], optional): 模型配置字典，如 API 密钥、模型路径等。默认为空字典。

        功能：
            1. 处理配置参数，若未提供则设为空字典。
            2. 向插件管理器注册支持的模型工厂（HuggingFaceEmbeddingModel、OpenAIModel）。
            3. 通过插件管理器加载指定的模型实例，并赋值给 self.embedding_model。

        注意：
            实际项目中，模型工厂的注册应通过扫描插件目录自动完成，这里为了示例清晰手动注册。
        """
        if config is None:
            config = {}

        # 注册模型工厂（实际使用时应该从插件目录加载）
        from backend.models.plugins import QwenEmbeddingModel, DeepSeekModel
        self.model_manager.register_model_factory("qwen-embedding", QwenEmbeddingModel)
        self.model_manager.register_model_factory("deepseek-chat", DeepSeekModel)

        # 加载指定模型
        self.embedding_model = self.model_manager.load_model(model_name, config)

    def retrieve(self, question: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """
        混合检索（向量 + BM25）召回候选切片
        """
        if parameters is None:
            parameters = {}

        search_type = parameters.get("search_type", "hybrid")
        max_results = parameters.get("max_results", 5)

        print(f"[{self.name}] 开始检索，策略: {search_type}, 最大结果数: {max_results}")

        candidates = []

        if search_type == "semantic":
            candidates.extend(self._semantic_search(question, max_results))
        elif search_type == "bm25":
            candidates.extend(self._bm25_search(question, max_results))
        else:
            # 混合检索
            semantic_candidates = self._semantic_search(question, max_results // 2)
            bm25_candidates = self._bm25_search(question, max_results)
            candidates.extend(semantic_candidates)
            candidates.extend(bm25_candidates)

        print(f"[{self.name}] 检索到 {len(candidates)} 个候选切片")

        # 去重并返回
        return self._deduplicate_candidates(candidates, max_results)

    def _semantic_search(self, question: str, limit: int) -> List[Dict[str, Any]]:
        """
        向量检索（语义相似性搜索）

        利用嵌入模型将用户问题转换为向量，然后在向量数据库中搜索最相似的文档块。
        结果会被缓存以提高性能。

        参数：
            question (str): 用户问题。
            limit (int): 期望返回的结果数量。

        返回：
            List[Dict[str, Any]]: 向量检索结果列表，结构由 VectorStore.search 定义。
        """
        try:
            # 尝试从向量缓存获取结果
            cache_key = f"semantic:{question}:{limit}"
            cached_result = vector_cache.get(cache_key)
            if cached_result is not None:
                return cached_result

            # 使用插件式嵌入模型
            if self.embedding_model is None:
                # 默认情况下使用占位向量（示例用）
                placeholder_vector = [0.1] * 384
            else:
                # 尝试从嵌入缓存获取向量
                embed_cache_key = f"embed:{question}"
                placeholder_vector = embedding_cache.get(embed_cache_key)
                if placeholder_vector is None:
                    placeholder_vector = self.embedding_model.embed(question)
                    embedding_cache.set(embed_cache_key, placeholder_vector)

            # 执行向量检索
            results = self.vector_store.search(placeholder_vector, limit)

            # 缓存结果
            vector_cache.set(cache_key, results)

            return results
        except Exception as e:
            print(f"[{self.name}] 向量检索失败: {e}")
            return []

    def _bm25_search(self, question: str, limit: int) -> List[Dict[str, Any]]:
        """BM25 检索（关键词匹配搜索）"""
        try:
            cache_key = f"bm25:{question}:{limit}"
            cached_result = vector_cache.get(cache_key)
            if cached_result is not None:
                print(f"[{self.name}] BM25 缓存命中")
                return cached_result

            results = self.bm25_index.search(question, limit)
            print(f"[{self.name}] BM25 检索返回 {len(results)} 个结果")

            vector_cache.set(cache_key, results)
            return results
        except Exception as e:
            print(f"[{self.name}] BM25 检索失败: {e}")
            return []

    def _deduplicate_candidates(self, candidates: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
        """
        候选切片去重

        由于混合检索可能召回重复的文本片段（向量和 BM25 都认为某片段相关），
        本方法基于文本内容进行去重，并返回不超过 limit 数量的唯一结果。

        参数：
            candidates (List[Dict[str, Any]]): 待去重的候选切片列表。
            limit (int): 去重后最多保留的数量。

        返回：
            List[Dict[str, Any]]: 去重后的候选切片列表。

        功能：
            1. 维护一个集合 seen_texts 记录已出现的文本内容。
            2. 遍历候选切片，若文本内容未出现过，则加入结果列表。
            3. 一旦结果数量达到 limit，提前终止遍历。
        """
        seen_texts = set()
        unique_candidates = []

        for candidate in candidates:
            text = candidate.get("text", "")
            if text not in seen_texts:
                seen_texts.add(text)
                unique_candidates.append(candidate)
                if len(unique_candidates) >= limit:
                    break

        return unique_candidates

    def set_reranker_model(self, model_name: str, config: Dict[str, Any] = None):
        """设置重排序模型"""
        if config is None:
            config = {}
        # 根据你的插件管理器加载重排序模型
        from backend.models.plugins import QwenRerankerModel  # 假设有这个插件
        self.model_manager.register_model_factory("qwen-reranker", QwenRerankerModel)
        self.reranker_model = self.model_manager.load_model(model_name, config)
