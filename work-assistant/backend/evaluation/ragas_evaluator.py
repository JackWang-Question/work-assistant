"""
RAGAS 评估器 - 封装 RAGAS 库的评估流程

使用 LLM-as-judge 评估语义级 RAG 指标：
- Faithfulness（忠实度）：答案是否忠于上下文
- ResponseRelevancy（答案相关性）：答案是否回应了问题
- LLMContextPrecisionWithReference（上下文精确率）
- ContextRecall（上下文召回率）

通过 OpenAI-compatible API 接入评判 LLM，复用项目已有的 DeepSeek 配置。
"""

import os
import sys
import types
import logging
import asyncio
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


def _patch_ragas_imports():
    """兼容处理：RAGAS 0.4.3 依赖 langchain_community.chat_models.vertexai.ChatVertexAI，
    但新版 langchain-community 中该模块不存在。创建虚拟模块和类避免 ImportError。
    同时处理 langchain_community.llms.VertexAI 的兼容。
    """
    # 创建 vertexai 子模块及其 ChatVertexAI 类
    module_path = "langchain_community.chat_models.vertexai"
    if module_path not in sys.modules:
        vertexai_module = types.ModuleType(module_path)

        # 创建虚拟 ChatVertexAI 类（继承 object 即可，RAGAS 仅用于类型判断）
        class _FakeChatVertexAI:
            """虚拟 ChatVertexAI，仅用于让 RAGAS 导入不报错"""
            pass

        vertexai_module.ChatVertexAI = _FakeChatVertexAI
        sys.modules[module_path] = vertexai_module

    # 处理 langchain_community.llms.VertexAI
    try:
        from langchain_community.llms import VertexAI as _RealVertexAI
    except ImportError:
        llms_path = "langchain_community.llms"
        if llms_path not in sys.modules:
            sys.modules[llms_path] = types.ModuleType(llms_path)
        if not hasattr(sys.modules[llms_path], 'VertexAI'):
            sys.modules[llms_path].VertexAI = type('VertexAI', (), {})


# 首次导入前先 patch
_patch_ragas_imports()


class RagasEvaluator:
    """RAGAS 评估器"""

    DEFAULT_METRICS = [
        "faithfulness",
        "answer_relevancy",
        "context_precision",
        "context_recall",
    ]

    def __init__(
        self,
        llm_config: Optional[Dict[str, Any]] = None,
        embedding_config: Optional[Dict[str, Any]] = None,
        metrics: Optional[List[str]] = None,
    ):
        """
        初始化 RAGAS 评估器

        参数：
            llm_config: LLM 配置，默认从环境变量读取 DeepSeek 配置
            embedding_config: Embedding 配置，默认从环境变量读取 SiliconFlow 配置
            metrics: 要评估的指标列表，默认 4 个核心指标
        """
        self.llm_config = llm_config or {
            "api_key": os.getenv("DEEPSEEK_API_KEY"),
            "model_name": os.getenv("LLM_MODEL", "deepseek-chat"),
            "api_base": os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1"),
        }
        self.embedding_config = embedding_config or {
            "api_key": os.getenv("SILICONFLOW_API_KEY"),
            "model_name": os.getenv("EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-4B"),
            "api_base": os.getenv("SILICONFLOW_API_BASE", "https://api.siliconflow.cn/v1"),
        }
        self.metrics = metrics or self.DEFAULT_METRICS

        self._ragas_llm = None
        self._ragas_embeddings = None
        self._ragas_metrics = None

    def _init_llm(self):
        """初始化 RAGAS 评判 LLM（OpenAI-compatible）"""
        if self._ragas_llm is not None:
            return

        try:
            from openai import OpenAI
            from ragas.llms import llm_factory

            client = OpenAI(
                api_key=self.llm_config["api_key"],
                base_url=self.llm_config["api_base"],
            )
            self._ragas_llm = llm_factory(self.llm_config["model_name"], client=client)
            logger.info(f"RAGAS LLM 初始化成功: {self.llm_config['model_name']}")
        except Exception as e:
            logger.error(f"RAGAS LLM 初始化失败: {e}")
            raise

    def _init_embeddings(self):
        """初始化 RAGAS Embedding（用于 AnswerRelevancy）

        ragas 0.4.3 的 ResponseRelevancy 仍调用旧版接口 embed_query/embed_documents，
        而新版 ragas.embeddings.OpenAIEmbeddings 只有 embed_text/aembed_text。
        因此使用 LangchainEmbeddingsWrapper 包装 langchain_openai.OpenAIEmbeddings，
        确保旧版接口可用。通过 OPENAI_API_KEY 环境变量 + openai_api_base 传入配置。
        """
        if self._ragas_embeddings is not None:
            return

        try:
            import os
            from langchain_openai import OpenAIEmbeddings as LCOpenAIEmbeddings
            from ragas.embeddings.base import LangchainEmbeddingsWrapper
            from ragas.run_config import RunConfig

            # langchain_openai.OpenAIEmbeddings 从 OPENAI_API_KEY 读取 key
            _original_key = os.environ.get("OPENAI_API_KEY")
            os.environ["OPENAI_API_KEY"] = self.embedding_config["api_key"]

            try:
                lc_emb = LCOpenAIEmbeddings(
                    model=self.embedding_config["model_name"],
                    openai_api_base=self.embedding_config["api_base"],
                )
            finally:
                # 恢复原始环境变量
                if _original_key is not None:
                    os.environ["OPENAI_API_KEY"] = _original_key
                else:
                    os.environ.pop("OPENAI_API_KEY", None)

            self._ragas_embeddings = LangchainEmbeddingsWrapper(
                lc_emb, run_config=RunConfig(timeout=180)
            )
            logger.info(f"RAGAS Embedding 初始化成功: {self.embedding_config['model_name']}")
        except Exception as e:
            logger.error(f"RAGAS Embedding 初始化失败: {e}")
            raise

    def _init_metrics(self):
        """初始化 RAGAS 评估指标"""
        if self._ragas_metrics is not None:
            return

        try:
            from ragas.metrics._faithfulness import Faithfulness
            from ragas.metrics._answer_relevance import ResponseRelevancy
            from ragas.metrics._context_precision import LLMContextPrecisionWithReference
            from ragas.metrics._context_recall import ContextRecall

            metric_map = {
                "faithfulness": Faithfulness(),
                "answer_relevancy": ResponseRelevancy(),
                "context_precision": LLMContextPrecisionWithReference(),
                "context_recall": ContextRecall(),
            }

            try:
                from ragas.metrics._factual_correctness import FactualCorrectness
                metric_map["factual_correctness"] = FactualCorrectness()
            except ImportError:
                pass

            try:
                from ragas.metrics._answer_correctness import AnswerCorrectness
                metric_map["answer_correctness"] = AnswerCorrectness()
            except ImportError:
                pass

            self._ragas_metrics = []
            for name in self.metrics:
                if name in metric_map:
                    self._ragas_metrics.append(metric_map[name])
                else:
                    logger.warning(f"未知指标: {name}, 跳过")

            logger.info(f"RAGAS 指标初始化成功: {self.metrics}")
        except Exception as e:
            logger.error(f"RAGAS 指标初始化失败: {e}")
            raise

    def _convert_to_samples(self, data: List[Dict[str, Any]]) -> List:
        """将项目数据格式转为 RAGAS SingleTurnSample

        数据映射：
            question -> user_input
            answer -> response
            contexts (List[str]) -> retrieved_contexts
            reference (str) -> reference
            reference_contexts (List[str]) -> reference_contexts
        """
        from ragas.dataset_schema import SingleTurnSample

        samples = []
        for item in data:
            contexts = item.get("contexts", [])
            if isinstance(contexts, list) and contexts and hasattr(contexts[0], "text"):
                # 处理 DocumentChunk 对象
                contexts = [c.text for c in contexts]

            sample = SingleTurnSample(
                user_input=item.get("question", ""),
                response=item.get("answer", ""),
                retrieved_contexts=contexts,
                reference=item.get("reference") or item.get("expected_answer"),
                reference_contexts=item.get("reference_contexts"),
            )
            samples.append(sample)

        return samples

    def evaluate_dataset(
        self,
        data: List[Dict[str, Any]],
        batch_size: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        批量评估数据集

        参数：
            data: 评估数据列表，每条包含 question, answer, contexts, reference 等
            batch_size: 批处理大小（可选）

        返回：
            包含各指标分数和详细信息的字典
        """
        self._init_llm()
        self._init_embeddings()
        self._init_metrics()

        from ragas.dataset_schema import EvaluationDataset

        samples = self._convert_to_samples(data)
        dataset = EvaluationDataset(samples=samples)

        logger.info(f"开始 RAGAS 评估，共 {len(samples)} 条样本，{len(self._ragas_metrics)} 个指标")

        try:
            result = asyncio.run(
                self._run_evaluate(dataset, batch_size)
            )
            return self._format_result(result)
        except Exception as e:
            logger.error(f"RAGAS 评估失败: {e}")
            raise

    async def _run_evaluate(self, dataset, batch_size=None):
        """异步运行 RAGAS evaluate"""
        from ragas import evaluate
        from ragas.run_config import RunConfig

        run_config = RunConfig(timeout=180, max_wait=60, max_retries=3)

        return await evaluate(
            dataset=dataset,
            metrics=self._ragas_metrics,
            llm=self._ragas_llm,
            embeddings=self._ragas_embeddings,
            run_config=run_config,
            batch_size=batch_size,
            show_progress=True,
        )

    def evaluate_single(
        self,
        question: str,
        answer: str,
        contexts: List[str],
        reference: Optional[str] = None,
        reference_contexts: Optional[List[str]] = None,
    ) -> Dict[str, float]:
        """
        单条评估便捷接口

        参数：
            question: 用户问题
            answer: 系统生成的答案
            contexts: 检索到的上下文文本列表
            reference: 标准答案（可选）
            reference_contexts: 标准上下文（可选）

        返回：
            各指标分数字典
        """
        data = [{
            "question": question,
            "answer": answer,
            "contexts": contexts,
            "reference": reference,
            "reference_contexts": reference_contexts,
        }]
        result = self.evaluate_dataset(data)
        return result.get("scores", {})

    def _format_result(self, result) -> Dict[str, Any]:
        """将 RAGAS EvaluationResult 格式化为项目标准格式"""
        formatted = {
            "scores": {},
            "per_sample": {},
            "metadata": {
                "metrics": self.metrics,
                "llm_model": self.llm_config["model_name"],
                "embedding_model": self.embedding_config["model_name"],
                "sample_count": 0,
            },
        }

        # 提取总体平均分数
        try:
            if hasattr(result, "scores_pandas"):
                scores_df = result.scores_pandas
                for metric_name in self.metrics:
                    if metric_name in scores_df.columns:
                        formatted["scores"][metric_name] = round(
                            scores_df[metric_name].mean(), 4
                        )
            elif hasattr(result, "_scores"):
                scores = result._scores
                for metric_name in self.metrics:
                    if metric_name in scores:
                        values = [v for v in scores[metric_name] if v is not None]
                        if values:
                            formatted["scores"][metric_name] = round(
                                sum(values) / len(values), 4
                            )
        except Exception as e:
            logger.warning(f"分数提取异常: {e}")

        # 提取每条样本的分数
        try:
            if hasattr(result, "scores_pandas"):
                scores_df = result.scores_pandas
                formatted["metadata"]["sample_count"] = len(scores_df)
                for idx, row in scores_df.iterrows():
                    sample_scores = {}
                    for metric_name in self.metrics:
                        if metric_name in scores_df.columns:
                            val = row.get(metric_name)
                            if val is not None:
                                sample_scores[metric_name] = round(val, 4)
                    formatted["per_sample"][str(idx)] = sample_scores
        except Exception as e:
            logger.warning(f"样本分数提取异常: {e}")

        return formatted