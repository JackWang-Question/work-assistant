"""
检索 Agent - 负责混合检索（向量 + BM25）

在 RAG 系统中扮演"信息搜集者"角色。
支持：
    1. 混合检索：向量语义检索 + BM25 关键词匹配
    2. 文档过滤：从问题中识别文档名称，进行元数据过滤
    3. 查询改写：调用 QueryRewriterAgent 优化检索词（可选）
    4. 结果缓存：检索结果缓存，避免重复计算
"""

import logging
from typing import Dict, Any, Optional, List, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

from backend.utils.vector_store import VectorStore
from backend.utils.bm25_index import BM25Index
from backend.utils.cache import vector_cache, embedding_cache

# 限制并发embedding请求数，防止冲击API限额
_embedding_semaphore = threading.Semaphore(3)
from backend.agents.document_recognizer import get_document_recognizer
from backend.models.schemas import (
    RetrieverInput,
    RetrieverOutput,
    DocumentChunk,
    AgentStatus,
    dict_to_chunk,
)

logger = logging.getLogger(__name__)


class RetrieverAgent:
    """检索 Agent"""

    def __init__(self):
        self.name = "RetrieverAgent"
        self.vector_store = VectorStore()
        self.bm25_index = BM25Index()
        self.embedding_model = None
        self.document_recognizer = get_document_recognizer()

        # 可选组件
        self.query_rewriter = None
        self.rewrite_enabled = True

    def set_embedding_model(self, model_name: str, config: Dict[str, Any] = None):
        """设置嵌入模型"""
        if config is None:
            config = {}

        from backend.models.plugin_manager import PluginModelManager
        from backend.models.plugins import QwenEmbeddingModel

        model_manager = PluginModelManager()
        model_manager.register_model_factory("qwen-embedding", QwenEmbeddingModel)

        self.embedding_model = model_manager.load_model(model_name, config)
        logger.info(f"[{self.name}] 嵌入模型已设置: {model_name}")

    def set_query_rewriter(self, rewriter):
        """设置查询改写器（依赖注入）"""
        self.query_rewriter = rewriter
        logger.info(f"[{self.name}] 查询改写器已配置")

    def retrieve(self, input_data: RetrieverInput) -> RetrieverOutput:
        """
        混合检索主入口

        参数：
            input_data: RetrieverInput 包含问题和检索参数

        返回：
            RetrieverOutput 包含候选切片列表
        """
        import time
        start_time = time.time()

        try:
            question = input_data.question
            search_type = input_data.search_type
            max_results = input_data.max_results
            enable_rewrite = input_data.enable_rewrite

            logger.info(
                f"[{self.name}] 开始检索",
                extra={"strategy": search_type, "max_results": max_results}
            )

            # ========== 文档名称识别与过滤 ==========
            where_filter = input_data.where_filter
            matched_documents = []
            match_details = {}

            if not where_filter and not input_data.skip_document_filter:
                matched_documents, match_details = self.document_recognizer.recognize(question)
                if matched_documents:
                    where_filter = self.document_recognizer.get_filter_condition(matched_documents)
                    logger.info(f"[{self.name}] 文档过滤: {matched_documents}")

            # ========== 查询改写（可选）==========
            queries = [question]

            if enable_rewrite and self.query_rewriter:
                from backend.models.schemas import QueryRewriteInput
                rewrite_result = self.query_rewriter.rewrite(QueryRewriteInput(question=question))
                if rewrite_result.was_rewritten and rewrite_result.rewritten_queries:
                    queries = [question] + rewrite_result.rewritten_queries
                    logger.info(f"[{self.name}] 查询改写: {question} → {rewrite_result.rewritten_queries}")

            # ========== 并行检索 ==========
            candidates = []

            if len(queries) == 1:
                # 单查询走串行，避免线程池开销
                candidates = self._search_single(queries[0], search_type, max_results, where_filter)
            else:
                # 多查询并行执行
                tasks = self._build_search_tasks(queries, search_type, max_results, where_filter)
                candidates = self._search_parallel(tasks)

            logger.debug(f"[{self.name}] 检索到 {len(candidates)} 个候选切片（去重前）")

            # ========== 去重 ==========
            unique_candidates = self._deduplicate_candidates(candidates, max_results * 2)

            # 判断是否需要重排
            need_rerank = len(unique_candidates) > 5

            logger.info(
                f"[{self.name}] 检索完成",
                extra={
                    "candidates": len(unique_candidates),
                    "matched_docs": len(matched_documents),
                    "need_rerank": need_rerank
                }
            )

            return RetrieverOutput(
                status=AgentStatus.SUCCESS,
                candidates=unique_candidates,
                matched_documents=matched_documents,
                match_details=match_details,
                where_filter=where_filter,
                total_count=len(unique_candidates),
                need_rerank=need_rerank,
                latency_ms=(time.time() - start_time) * 1000
            )

        except Exception as e:
            logger.error(f"[{self.name}] 检索失败: {e}")
            return RetrieverOutput(
                status=AgentStatus.ERROR,
                error_type=type(e).__name__,
                error_message=str(e),
                latency_ms=(time.time() - start_time) * 1000
            )

    def _semantic_search(self, question: str, limit: int, where_filter: Dict[str, Any] = None) -> list:
        """向量检索（带并发限流保护）"""
        try:
            filter_key = str(where_filter) if where_filter else "none"
            cache_key = f"semantic:{question}:{limit}:{filter_key}"
            cached_result = vector_cache.get(cache_key)
            if cached_result is not None:
                return [dict_to_chunk(c) for c in cached_result]

            if self.embedding_model is None:
                placeholder_vector = [0.1] * 384
            else:
                embed_cache_key = f"embed:{question}"
                placeholder_vector = embedding_cache.get(embed_cache_key)
                if placeholder_vector is None:
                    with _embedding_semaphore:
                        placeholder_vector = self.embedding_model.embed(question)
                    embedding_cache.set(embed_cache_key, placeholder_vector)

            results = self.vector_store.search(placeholder_vector, limit, where_filter)
            chunks = [dict_to_chunk(r) for r in results]
            vector_cache.set(cache_key, results)
            return chunks

        except Exception as e:
            logger.error(f"[{self.name}] 向量检索失败: {e}")
            return []

    def _bm25_search(self, question: str, limit: int) -> list:
        """BM25 检索"""
        try:
            cache_key = f"bm25:{question}:{limit}"
            cached_result = vector_cache.get(cache_key)
            if cached_result is not None:
                logger.debug(f"[{self.name}] BM25 缓存命中")
                return [dict_to_chunk(c) for c in cached_result]

            results = self.bm25_index.search(question, limit)
            logger.debug(f"[{self.name}] BM25 检索返回 {len(results)} 个结果")

            chunks = [dict_to_chunk(r) for r in results]
            vector_cache.set(cache_key, results)
            return chunks

        except Exception as e:
            logger.error(f"[{self.name}] BM25 检索失败: {e}")
            return []

    def _deduplicate_candidates(self, candidates: list, limit: int) -> list:
        """候选切片去重，距离相同时在按 source+text 确定性排序"""
        seen_texts = {}

        for candidate in candidates:
            text = candidate.text
            distance = candidate.distance

            if text not in seen_texts:
                seen_texts[text] = candidate
            elif distance < seen_texts[text].distance:
                seen_texts[text] = candidate
            elif distance == seen_texts[text].distance:
                # 距离相同时在按 source+text 选字典序更小的，消除并行顺序依赖
                existing_key = seen_texts[text].source + seen_texts[text].text
                new_key = candidate.source + candidate.text
                if new_key < existing_key:
                    seen_texts[text] = candidate

        unique_candidates = list(seen_texts.values())

        # 按距离排序，距离相同时在按 source 确定性排序
        unique_candidates.sort(key=lambda x: (x.distance, x.source or ""))

        return unique_candidates[:limit]

    def update_document_index(self, document_names: list = None):
        """
        更新文档索引（用于文档名称识别）

        参数：
            document_names: 文档名称列表（已废弃，现在从元数据同步）
        """
        # 从元数据同步原始文件名
        self.document_recognizer.update_from_metadata()
        logger.info(f"[{self.name}] 文档索引已更新，共 {len(self.document_recognizer.get_document_names())} 个文档")

    # ==================== 并行检索辅助方法 ====================

    def _search_single(self, query: str, search_type: str,
                       max_results: int, where_filter: Dict[str, Any] = None) -> list:
        """单查询检索（hybrid模式并行，其余串行）"""
        if search_type == "semantic":
            return self._semantic_search(query, max_results, where_filter)
        elif search_type == "bm25":
            return self._bm25_search(query, max_results)
        else:
            # hybrid: 语义+BM25并行，延迟取决于最慢的那个
            with ThreadPoolExecutor(max_workers=2) as executor:
                sem_future = executor.submit(
                    self._semantic_search, query, max_results // 2, where_filter
                )
                bm25_future = executor.submit(
                    self._bm25_search, query, max_results
                )
                return sem_future.result() + bm25_future.result()

    def _build_search_tasks(self, queries: List[str], search_type: str,
                            max_results: int, where_filter: Dict[str, Any] = None
                            ) -> List[Tuple[str, str, int, Dict[str, Any] | None]]:
        """构建并行检索任务列表，每个元素为 (strategy, query, limit, where_filter)"""
        tasks = []
        for query in queries:
            if search_type == "semantic":
                tasks.append(("semantic", query, max_results, where_filter))
            elif search_type == "bm25":
                tasks.append(("bm25", query, max_results, None))
            else:
                tasks.append(("semantic", query, max_results // 2, where_filter))
                tasks.append(("bm25", query, max_results, None))
        return tasks

    def _search_parallel(self, tasks: List[Tuple]) -> list:
        """并行执行检索任务"""
        candidates = []
        max_workers = min(len(tasks), 4)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {}
            for strategy, query, limit, wf in tasks:
                if strategy == "semantic":
                    future = executor.submit(self._semantic_search, query, limit, wf)
                else:
                    future = executor.submit(self._bm25_search, query, limit)
                future_map[future] = strategy

            for future in as_completed(future_map):
                try:
                    results = future.result()
                    candidates.extend(results)
                except Exception as e:
                    strategy = future_map[future]
                    logger.warning(f"[{self.name}] 并行检索任务({strategy})失败: {e}")

        return candidates

    # ==================== 兼容旧接口 ====================

    def set_llm_model(self, model_name: str, config: Dict[str, Any] = None):
        """兼容旧接口"""
        logger.warning(f"[{self.name}] set_llm_model 已弃用，请使用 QueryRewriterAgent")

    def set_reranker_model(self, model_name: str, config: Dict[str, Any] = None):
        """兼容旧接口"""
        pass