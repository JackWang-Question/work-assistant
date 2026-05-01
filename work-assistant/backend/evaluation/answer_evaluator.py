#!/usr/bin/env python3
"""
系统评估模块 - 答案质量评估器

本模块提供了对 RAG 系统生成答案进行量化评估的能力。
通过三个核心维度——相关性、准确性、完整性——对答案进行打分，
并支持加权综合评分，用于离线评测、A/B 测试或系统迭代优化。

主要类：
    AnswerQualityEvaluator: 答案质量评估器，封装了各评估算法和综合评分逻辑。
"""

import re
from typing import Dict, Any, List
import difflib


class AnswerQualityEvaluator:
    """
    答案质量评估器

    提供了一系列方法，用于从多个角度评估生成答案的质量。
    该类不依赖任何外部模型，所有评估均基于规则和统计计算，轻量且可解释。

    评估维度：
        1. 相关性（Relevance）：答案与问题及上下文的相关程度。
        2. 准确性（Accuracy）：答案与标准答案（如有）的相似度。
        3. 完整性（Completeness）：答案是否覆盖了预期的关键信息点。

    使用场景：
        - 离线评估：对比不同检索策略、模型参数下的答案质量。
        - 上线前验证：确保答案满足最低质量标准。
        - 用户反馈分析：量化用户投诉的答案是否存在质量问题。
    """

    def __init__(self):
        """
        初始化评估器

        当前无需额外配置，所有方法均为无状态函数。
        """
        pass

    def evaluate_relevance(self, question: str, answer: str, context: List[str]) -> Dict[str, Any]:
        """
        评估答案的相关性

        通过计算问题关键词与答案关键词的重叠程度，以及答案与上下文文本的匹配度，
        综合得出相关性评分（0.0 ~ 1.0）。

        算法逻辑：
            1. 提取问题和答案的英文单词（字母数字组合），转为小写后构建词集合。
            2. 计算词重叠度（Overlap）：答案包含的问题词数 / 问题总词数。
            3. 遍历所有上下文片段，统计答案词汇出现在至少一个上下文片段中的频次。
            4. 综合评分公式：
               relevance_score = min(1.0, overlap + 0.5 * (匹配的上下文数 / 总上下文数))

        参数：
            question (str): 用户原始问题。
            answer (str): 系统生成的答案文本。
            context (List[str]): 检索到的上下文片段列表（每个元素为一段文本）。

        返回：
            Dict[str, Any]: 包含以下键的字典：
                - score (float): 相关性评分（0.0 ~ 1.0）。
                - details (Dict): 详细中间计算结果：
                    - word_overlap (float): 问题-答案词重叠率。
                    - context_matches (int): 答案词汇命中上下文的片段数量。
                    - total_context (int): 上下文片段总数。

        注意：
            - 本方法仅处理英文单词，中文等非字母字符会被 `\w+` 忽略。
              如需支持中文，应改用结巴分词或简单的字符级处理。
        """
        # 提取问题中的英文单词集合（小写）
        question_words = set(re.findall(r'\w+', question.lower()))
        # 提取答案中的英文单词集合（小写）
        answer_words = set(re.findall(r'\w+', answer.lower()))

        # 计算词重叠度：答案中包含的问题词比例
        if question_words:
            overlap = len(question_words & answer_words) / len(question_words)
        else:
            overlap = 0.0

        # 统计答案词汇出现在上下文片段中的数量
        context_match = 0
        for ctx in context:
            ctx_words = set(re.findall(r'\w+', ctx.lower()))
            # 若答案词汇与当前上下文有任何交集，认为该上下文片段被“命中”
            if ctx_words & answer_words:
                context_match += 1

        # 综合评分：词重叠度 + 上下文命中率的一半（上限 1.0）
        relevance_score = min(1.0, overlap + 0.5 * (context_match / len(context) if context else 0))

        return {
            "score": relevance_score,
            "details": {
                "word_overlap": overlap,
                "context_matches": context_match,
                "total_context": len(context)
            }
        }

    def evaluate_accuracy(self, answer: str, expected_answer: str) -> Dict[str, Any]:
        """
        评估答案的准确性（基于文本相似度）

        当存在标准答案时，使用序列匹配器（difflib.SequenceMatcher）计算
        生成答案与期望答案的字符串相似度，作为准确性评分。

        算法：
            使用 Ratcliff-Obershelp 算法计算两个字符串的相似度比率（0.0 ~ 1.0），
            该算法找出最长的连续匹配子序列，对编辑距离的变体。

        参数：
            answer (str): 系统生成的答案。
            expected_answer (str): 期望的标准答案。

        返回：
            Dict[str, Any]: 包含以下键的字典：
                - score (float): 准确性评分（0.0 ~ 1.0）。
                - details (Dict):
                    - similarity_ratio (float): difflib 计算的原始相似度值。
        """
        # 使用 difflib 计算两个字符串的相似度比率（忽略大小写）
        similarity = difflib.SequenceMatcher(None, answer.lower(), expected_answer.lower()).ratio()

        # 直接以相似度作为准确性评分
        accuracy_score = similarity

        return {
            "score": accuracy_score,
            "details": {
                "similarity_ratio": similarity
            }
        }

    def evaluate_completeness(self, answer: str, expected_elements: List[str]) -> Dict[str, Any]:
        """
        评估答案的完整性

        通过检查答案中是否包含一系列预期的关键信息元素（关键词或短语），
        计算包含的比例，作为完整性评分。

        参数：
            answer (str): 系统生成的答案。
            expected_elements (List[str]): 预期答案应包含的关键元素列表。

        返回：
            Dict[str, Any]: 包含以下键的字典：
                - score (float): 完整性评分（0.0 ~ 1.0）。
                - details (Dict):
                    - found_elements (List[str]): 在答案中找到的元素列表。
                    - total_expected (int): 预期的元素总数。
                    - found_count (int): 实际找到的元素数量。

        注意：
            - 匹配方式为简单的子字符串包含（忽略大小写）。
            - 若 expected_elements 为空，则答案非空即给 1.0 分，否则 0.0 分。
        """
        answer_lower = answer.lower()
        found_elements = []

        # 遍历预期元素，检查是否在答案中出现（子串匹配）
        for element in expected_elements:
            if element.lower() in answer_lower:
                found_elements.append(element)

        # 计算完整性分数：找到的元素数 / 总预期元素数
        if expected_elements:
            completeness_score = len(found_elements) / len(expected_elements)
        else:
            # 无预期元素时，默认认为完整（除非答案为空）
            completeness_score = 1.0 if answer else 0.0

        return {
            "score": completeness_score,
            "details": {
                "found_elements": found_elements,
                "total_expected": len(expected_elements),
                "found_count": len(found_elements)
            }
        }

    def evaluate_answer_quality(self, question: str, answer: str, expected_answer: str = "",
                                context: List[str] = None, expected_elements: List[str] = None) -> Dict[str, Any]:
        """
        综合评估答案质量

        聚合相关性、准确性、完整性三个维度的评分，按预设权重计算加权总分。
        这是一个便捷的顶层接口，适用于大多数评估场景。

        参数：
            question (str): 用户问题。
            answer (str): 系统生成的答案。
            expected_answer (str, optional): 标准答案，若提供则参与准确性评分。
            context (List[str], optional): 检索到的上下文片段列表，用于相关性评估。
            expected_elements (List[str], optional): 预期关键元素列表，用于完整性评估。

        返回：
            Dict[str, Any]: 包含以下键的字典：
                - final_score (float): 加权综合评分（0.0 ~ 1.0）。
                - metrics (Dict): 各维度评分的详细结果，包含：
                    - relevance (Dict): 相关性评估结果。
                    - accuracy (Dict): 准确性评估结果。
                    - completeness (Dict): 完整性评估结果。

        评分权重：
            - 相关性：40%
            - 准确性：40%
            - 完整性：20%
            权重可根据业务需求调整，总和应为 1.0。
        """
        # 处理默认参数
        if context is None:
            context = []
        if expected_elements is None:
            expected_elements = []

        # 相关性评估（必须提供 context）
        relevance = self.evaluate_relevance(question, answer, context)

        # 准确性评估（仅在提供标准答案时有效，否则默认满分）
        if expected_answer:
            accuracy = self.evaluate_accuracy(answer, expected_answer)
        else:
            accuracy = {"score": 1.0, "details": {}}

        # 完整性评估（仅在提供预期元素时有效，否则默认满分）
        if expected_elements:
            completeness = self.evaluate_completeness(answer, expected_elements)
        else:
            completeness = {"score": 1.0, "details": {}}

        # 定义各维度的权重（可根据实际场景调整）
        weights = {"relevance": 0.4, "accuracy": 0.4, "completeness": 0.2}

        # 计算加权综合得分
        final_score = (
                relevance["score"] * weights["relevance"] +
                accuracy["score"] * weights["accuracy"] +
                completeness["score"] * weights["completeness"]
        )

        # 返回综合结果
        return {
            "final_score": final_score,
            "metrics": {
                "relevance": relevance,
                "accuracy": accuracy,
                "completeness": completeness
            }
        }