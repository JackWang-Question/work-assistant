from typing import List, Dict, Any

class FactCheckerAgent:
    """事实检查 Agent - 负责验证答案与原文的事实一致性

    这个 Agent 主要用于验证生成的答案是否与提供的上下文原文保持事实一致性，
    确保回答的准确性。"""

    def __init__(self):
        """初始化事实检查 Agent

        功能:
            1. 设置 Agent 的名称"""
        # 设置 Agent 的名称标识符
        self.name = "FactCheckerAgent"

    def check(self, answer_draft: str, context_chunks: List[Dict[str, Any]]) -> tuple:
        """
        验证答案与原文的事实一致性

        参数:
            answer_draft (str): 答案草稿文本
            context_chunks (List[Dict[str, Any]]): 包含上下文原文的文本块列表，每个块包含:
                - text: 文本内容
                - 其他元数据信息

        返回:
            tuple: 返回包含两个元素的元组:
                - answer_draft: 原始答案草稿（不修改）
                - dict: 包含以下键值对的字典:
                    - consistency_score: 一致性评分 (0.0-1.0)
                    - correction_suggestions: 修正建议列表

        功能:
            1. 计算答案与上下文的一致性评分
            2. 生成可能需要的修正建议
            3. 返回原始答案和验证结果"""
        # 简单的事实一致性检查
        # 实际项目中会进行更复杂的验证，如语义相似度计算、实体识别等

        # 计算一致性评分（0.0-1.0）
        consistency_score = self._calculate_consistency(answer_draft, context_chunks)

        # 生成修正建议（如果需要）
        correction_suggestions = self._generate_suggestions(answer_draft, context_chunks)

        # 返回原始答案草稿和验证结果
        return answer_draft, {
            "consistency_score": consistency_score,            # 一致性评分
            "correction_suggestions": correction_suggestions   # 修正建议
        }

    def _calculate_consistency(self, answer: str, context_chunks: List[Dict[str, Any]]) -> float:
        """计算事实一致性评分

        参数:
            answer (str): 待检查的答案文本
            context_chunks (List[Dict[str, Any]]): 上下文文本块列表

        返回:
            float: 一致性评分，范围在 [0.3, 1.0] 之间

        功能:
            1. 将答案和上下文转为小写便于比较
            2. 提取上下文中的所有文本内容
            3. 计算答案与上下文的关键词重叠程度
            4. 基于 Jaccard 相似度计算一致性评分

        评分说明:
            - 0.0 - 完全不一致
            - 1.0 - 完全一致
            - 0.3-1.0 - 评分区间，通常 0.8 以上为高一致性"""
        # 简化的检查逻辑
        # 在实际项目中，应该：
        # 1. 分析答案中的关键事实
        # 2. 在上下文中验证这些事实
        # 3. 计算一致性分数

        # 如果没有上下文，返回中等评分（0.5）
        if not context_chunks:
            return 0.5  # 没有上下文时给中等评分

        # 基于答案和上下文内容的关键词匹配来粗略评估
        answer_lower = answer.lower()  # 将答案转为小写
        # 合并所有上下文块的文本内容，并转为小写
        context_text = " ".join([chunk.get("text", "") for chunk in context_chunks]).lower()

        # 计算匹配的关键词数量
        answer_words = set(answer_lower.split())  # 将答案分词并转为集合（去重）
        context_words = set(context_text.split())  # 将上下文分词并转为集合（去重）

        # 计算交集和并集
        intersection = len(answer_words & context_words)  # 两个集合的交集大小
        union = len(answer_words | context_words)         # 两个集合的并集大小

        if union == 0:
            return 0.5  # 如果没有词汇，返回中等评分

        # 简单的 Jaccard 相似度计算
        similarity = intersection / union

        # 调整为一致性评分（0.3-1.0）
        # 通过添加 0.3 使最低评分不低于 0.3，防止过于低的评分
        return max(0.3, min(1.0, similarity + 0.3))

    def _generate_suggestions(self, answer: str, context_chunks: List[Dict[str, Any]]) -> List[str]:
        """生成修正建议

        参数:
            answer (str): 待检查的答案文本
            context_chunks (List[Dict[str, Any]]): 上下文文本块列表

        返回:
            List[str]: 包含修正建议的字符串列表

        功能:
            1. 检查答案长度是否过短
            2. 检查答案中是否包含不完整的表达
            3. 检查答案是否引用了上下文内容
            4. 生成相应的改进建议"""
        suggestions = []  # 存储建议列表

        # 简单的建议逻辑
        # 检查答案是否过短
        if len(answer) < 20:
            suggestions.append("答案过于简短，可以提供更多细节")

        # 检查是否包含可能的错误信息（基于简单的规则）
        # 检查是否包含"未知"或"抱歉"等词语
        if "未知" in answer or "抱歉" in answer:
            suggestions.append("可以提供更具体的答案，而不仅仅是最简回答")

        # 如果有上下文但答案未引用，给出建议
        if context_chunks and ("引用" not in answer.lower() and "参考" not in answer.lower()):
            suggestions.append("建议在答案中引用相关文档片段以提高可信度")

        # 返回生成的建议列表
        return suggestions
