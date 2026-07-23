"""
相关性判断 Agent - 负责判断检索结果与问题的相关性

支持两种模式：
    1. 规则模式：基于关键词匹配计算相关性分数（默认）
    2. LLM 重排：使用 LLM 对候选切片进行精细相关性打分（可选）
"""

import re
import logging
from typing import Dict, Any, Optional

from backend.models.plugin_manager import PluginModelManager
from backend.models.schemas import (
    JudgeInput,
    JudgeOutput,
    DocumentChunk,
    AgentStatus,
)

logger = logging.getLogger(__name__)


class RelevanceJudgeAgent:
    """相关性判断 Agent"""

    _jieba_initialized = False

    def __init__(self):
        self.name = "RelevanceJudgeAgent"
        self.model_manager = PluginModelManager()
        self.llm_model = None

        # 配置参数
        self.rerank_enabled = True
        self.rerank_threshold = 5
        self.min_relevance_score = 0.15
        self.rerank_batch_size = 5

    @classmethod
    def _ensure_jieba(cls):
        """懒初始化 jieba + 金融自定义词典，避免启动时阻塞"""
        if cls._jieba_initialized:
            return
        try:
            import jieba
            # 金融领域高频术语，默认词典拆不准的
            for term in [
                "融资融券", "转融通", "风险揭示书", "风险揭示", "风险管理制度",
                "投资限制", "投资组合", "公募基金", "私募基金", "基金合同",
                "基金托管", "基金管理", "合格投资者", "风险等级", "风险偏好",
                "净值波动", "偏差度", "跟踪误差", "最大回撤", "止损线",
                "预警线", "开放式基金", "封闭式基金", "ETF联接",
                "大宗交易", "场外衍生品", "收益互换", "场外期权",
            ]:
                jieba.add_word(term)
            cls._jieba_initialized = True
        except ImportError:
            pass

    def set_llm_model(self, model_name: str, config: Dict[str, Any] = None):
        """设置 LLM 模型（用于重排）"""
        if config is None:
            config = {}

        from backend.models.plugins import DeepSeekModel, QwenChatModel
        self.model_manager.register_model_factory("deepseek-chat", DeepSeekModel)
        self.model_manager.register_model_factory("qwen-chat", QwenChatModel)

        self.llm_model = self.model_manager.load_model(model_name, config)
        logger.info(f"[{self.name}] LLM 模型已设置: {model_name}")

    def judge(self, input_data: JudgeInput) -> JudgeOutput:
        """
        判断检索结果与问题的相关性，过滤低质量切片

        参数：
            input_data: JudgeInput 包含问题和候选切片

        返回：
            JudgeOutput 包含过滤后的相关切片
        """
        import time
        start_time = time.time()

        try:
            candidates = input_data.candidates
            question = input_data.question

            if not candidates:
                return JudgeOutput(
                    status=AgentStatus.PARTIAL,
                    relevant_chunks=[],
                    filtered_count=0,
                    total_candidates=0,
                    score_method="none",
                    latency_ms=(time.time() - start_time) * 1000
                )

            # 选择打分策略
            need_rerank = input_data.need_rerank and self.rerank_enabled and self.llm_model
            need_rerank = need_rerank and len(candidates) >= self.rerank_threshold

            if need_rerank:
                logger.info(f"[{self.name}] 使用 LLM 重排打分")
                scored_candidates = self._llm_rerank(question, candidates)
                score_method = "llm_rerank"
            else:
                logger.info(f"[{self.name}] 使用规则打分")
                scored_candidates = self._rule_score(question, candidates)
                score_method = "rule"

            # 过滤低相关性候选
            filtered = [
                c for c in scored_candidates
                if c.relevance_score >= self.min_relevance_score
            ]

            # 按分数排序
            filtered.sort(key=lambda x: x.relevance_score, reverse=True)

            # 构建打分明细
            kept_sources = {id(c) for c in filtered}
            scoring_details = []
            for rank, c in enumerate(scored_candidates, 1):
                scoring_details.append({
                    "rank": rank,
                    "text_preview": c.text[:100] + "..." if len(c.text) > 100 else c.text,
                    "source": c.source,
                    "relevance_score": round(c.relevance_score, 3),
                    "kept": c.relevance_score >= self.min_relevance_score,
                })

            logger.info(
                f"[{self.name}] 过滤完成",
                extra={
                    "total": len(candidates),
                    "filtered": len(filtered),
                    "method": score_method
                }
            )

            return JudgeOutput(
                status=AgentStatus.SUCCESS,
                relevant_chunks=filtered,
                filtered_count=len(candidates) - len(filtered),
                total_candidates=len(candidates),
                score_method=score_method,
                scoring_details=scoring_details,
                latency_ms=(time.time() - start_time) * 1000
            )

        except Exception as e:
            logger.error(f"[{self.name}] 相关性判断失败: {e}")
            return JudgeOutput(
                status=AgentStatus.ERROR,
                error_type=type(e).__name__,
                error_message=str(e),
                latency_ms=(time.time() - start_time) * 1000
            )

    def _rule_score(self, question: str, candidates: list) -> list:
        """规则打分：基于关键词匹配"""
        scored_candidates = []

        for candidate in candidates:
            score = self._calculate_relevance_score(question, candidate)
            # 创建带分数的新对象
            scored_chunk = DocumentChunk(
                text=candidate.text,
                source=candidate.source,
                page=candidate.page,
                chunk_type=candidate.chunk_type,
                distance=candidate.distance,
                relevance_score=score,
                metadata=candidate.metadata
            )
            scored_candidates.append(scored_chunk)

        return scored_candidates

    def _llm_rerank(self, question: str, candidates: list) -> list:
        """LLM 重排：对候选切片进行精细相关性打分"""
        scored_candidates = []
        batch_size = self.rerank_batch_size

        for i in range(0, len(candidates), batch_size):
            batch = candidates[i:i + batch_size]
            batch_scores = self._rerank_batch(question, batch)

            for j, candidate in enumerate(batch):
                scored_chunk = DocumentChunk(
                    text=candidate.text,
                    source=candidate.source,
                    page=candidate.page,
                    chunk_type=candidate.chunk_type,
                    distance=candidate.distance,
                    relevance_score=batch_scores[j] if j < len(batch_scores) else 0.3,
                    metadata=candidate.metadata
                )
                scored_candidates.append(scored_chunk)

        return scored_candidates

    def _rerank_batch(self, question: str, batch: list) -> list:
        """对一批候选进行 LLM 重排打分"""
        if not self.llm_model or not batch:
            return [0.3] * len(batch)

        # 构建提示词
        snippets = []
        for i, c in enumerate(batch):
            text = c.text[:300]  # 截断避免过长
            snippets.append(f"[文档{i+1}] {text}")

        snippets_text = "\n\n".join(snippets)

        prompt = f"""请判断以下每个文档片段与用户问题的相关性，给出0到1之间的分数。

评分标准：
- 1.0: 完全相关，直接回答问题
- 0.7: 高度相关，包含关键信息
- 0.5: 部分相关，有一定参考价值
- 0.3: 低相关，信息较少
- 0.0: 不相关，完全不匹配

用户问题：{question}

文档片段：
{snippets_text}

请按以下格式输出分数（每行一个分数，只输出数字）：
文档1: 分数
文档2: 分数
文档3: 分数
..."""

        try:
            response = self.llm_model.inference(prompt, max_tokens=100, temperature=0.1)

            # 解析分数
            scores = []
            for line in response.strip().split('\n'):
                match = None
                if ':' in line:
                    parts = line.split(':')
                    for part in parts:
                        try:
                            score = float(part.strip())
                            if 0 <= score <= 1:
                                match = score
                                break
                        except:
                            pass
                if match is None:
                    try:
                        score = float(line.strip())
                        if 0 <= score <= 1:
                            match = score
                    except:
                        pass

                if match is not None:
                    scores.append(match)

            while len(scores) < len(batch):
                scores.append(0.3)

            return scores[:len(batch)]

        except Exception as e:
            logger.error(f"[{self.name}] LLM 重排失败: {e}")
            return [0.3] * len(batch)

    def _calculate_relevance_score(self, question: str, candidate: DocumentChunk) -> float:
        """计算候选切片与问题的相关性分数（基于 jieba 分词的关键词匹配）"""
        text = candidate.text
        if not text:
            return 0.0

        question_keywords = self._extract_keywords(question)
        text_keywords = self._extract_keywords(text)
        text_lower = text.lower()

        if not question_keywords:
            return 0.0

        score = 0.0
        matched_count = 0

        for keyword in question_keywords:
            if keyword in text_lower:
                matched_count += 1
                count = text_lower.count(keyword)
                score += 0.25 + min(count * 0.1, 0.25)
            # jieba 分出的词在 text 分词结果中也出现（词级匹配）
            elif keyword in text_keywords:
                matched_count += 1
                score += 0.2

        # 匹配率加权
        match_ratio = matched_count / len(question_keywords)
        score = score * (0.4 + match_ratio * 0.6)

        return min(score, 1.0)

    def _extract_keywords(self, text: str) -> list:
        """提取关键词（jieba 分词 + 金融自定义词典，fallback 到字符 bigram）"""
        try:
            import jieba
            self._ensure_jieba()
            words = jieba.lcut(text.lower())
        except ImportError:
            import re
            clean = re.sub(r'[^一-鿿]', '', text.lower())
            words = [clean[i:i+2] for i in range(len(clean) - 1)] if len(clean) >= 2 else []

        stopwords = self._stopwords()
        return [w for w in words if len(w) > 1 and w not in stopwords]

    def _stopwords(self) -> set:
        """相关性判断专用停用词"""
        return {
            "的", "了", "在", "是", "我", "有", "和", "就", "不", "人",
            "都", "一", "一个", "上", "也", "很", "到", "说", "要", "去",
            "你", "会", "着", "没有", "看", "好", "自己", "这", "他",
            "它", "们", "那", "些", "什么", "可以", "可能", "因为", "所以",
            "但是", "而且", "或者", "以及", "等等", "关于", "对于", "根据",
            "吗", "呢", "啊", "吧", "怎么", "这个", "那个",
        }
