from typing import List, Dict, Any


class RelevanceJudgeAgent:
    """相关性判断 Agent - 负责判断检索结果与问题的相关性，过滤低质量切片"""

    def __init__(self):
        """初始化相关性判断 Agent"""
        self.name = "RelevanceJudgeAgent"

    def judge(self, question: str, candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        判断检索结果与问题的相关性，过滤低质量切片
        """
        print(f"[{self.name}] 判断 {len(candidates)} 个候选切片的相关性")

        # 如果没有候选切片，直接返回空列表
        if not candidates:
            return []

        scored_candidates = []

        for candidate in candidates:
            score = self._calculate_relevance_score(question, candidate)
            # 降低阈值，避免过滤掉太多结果
            if score > 0.1:  # 降低阈值到0.1
                enhanced_candidate = candidate.copy()
                enhanced_candidate["relevance_score"] = score
                scored_candidates.append(enhanced_candidate)

        # 按相关性分数降序排序
        scored_candidates.sort(key=lambda x: x["relevance_score"], reverse=True)

        print(f"[{self.name}] 过滤后保留 {len(scored_candidates)} 个相关切片")
        return scored_candidates

    def _calculate_relevance_score(self, question: str, candidate: Dict[str, Any]) -> float:
        """计算候选切片与问题的相关性分数（支持中文）"""
        text = candidate.get("text", "")
        if not text:
            return 0.0

        # 提取关键词（支持中文）
        question_keywords = self._extract_keywords(question)
        text_lower = text.lower()

        # 计算匹配分数
        score = 0.0
        for keyword in question_keywords:
            if keyword in text_lower:
                score += 0.15

        # 词频控制
        score = min(score, 1.0)

        return score

    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词（简单中英文分词）"""
        keywords = []
        for word in text.split():
            if word.isascii():
                # 英文单词
                keywords.append(word.lower())
            else:
                # 中文按字符分割
                keywords.extend(list(word))
        return keywords