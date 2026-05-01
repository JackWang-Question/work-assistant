from typing import Dict, Any, List
import json


class TaskRouterAgent:
    """
    任务路由 Agent - 负责分析用户意图，规划执行路径

    在多 Agent 协作系统中，本 Agent 扮演“调度中心”的角色。
    它接收用户原始问题，通过关键词匹配等规则快速判断问题的意图类别，
    然后为下游 Agent 编排一条最优的执行流水线（plan），并附带推荐的检索参数。

    设计目的：
        1. 避免对所有问题都执行相同的复杂流程，根据意图差异化处理。
        2. 将意图识别与执行逻辑解耦，便于后续引入更智能的分类模型。
        3. 为系统提供可观测的决策依据（意图标签、执行计划）。

    典型输出：
        {
            "intent": "comparison",
            "plan": ["RetrieverAgent: ...", "RelevanceJudgeAgent: ...", ...],
            "parameters": {"search_type": "hybrid", "max_results": 10}
        }
    """

    def __init__(self):
        """初始化任务路由 Agent

        功能：
            设置 Agent 的名称标识符。本 Agent 无状态，无需加载外部依赖。
        """
        self.name = "TaskRouterAgent"

    def route(self, question: str) -> Dict[str, Any]:
        """
        分析用户意图并规划执行路径

        本方法是路由器的核心入口。它接收用户问题，通过基于规则的关键词匹配
        判断问题的意图类别，并返回相应的执行计划和推荐参数。

        参数：
            question (str): 用户输入的原始问题字符串。

        返回：
            Dict[str, Any]: 包含以下字段的字典：
                - intent (str): 识别出的意图类别，可选值：
                    * "summarization"     : 总结/概括类任务
                    * "comparison"        : 比较/对比类任务
                    * "calculation"       : 计算/统计类任务
                    * "general_question"  : 普通问答（默认）
                - plan (List[str]): 建议执行的 Agent 流水线顺序，每个元素为
                                    “Agent名: 任务描述”的字符串。
                - parameters (Dict[str, Any]): 推荐传递给检索 Agent 的参数，
                    包含 search_type（检索类型）和 max_results（最大召回数）。

        功能：
            1. 将问题文本转为小写，便于关键词匹配。
            2. 按优先级检查问题中是否包含特定关键词：
                - 总结/概括/摘要 → 意图为 summarization
                - 比较/对比/区别 → 意图为 comparison
                - 计算/统计/数字 → 意图为 calculation
            3. 若均未命中，则回退到默认的 general_question 意图。
            4. 为每种意图预设不同的执行计划和检索策略，平衡效率与准确性。
        """
        # 转换为小写，避免大小写敏感导致匹配失败
        question_lower = question.lower()

        # 意图 1：总结/概括类
        if any(keyword in question_lower for keyword in ['总结', '概括', '摘要']):
            return {
                "intent": "summarization",
                "plan": [
                    "RetrieverAgent: 检索相关文档片段",
                    "RelevanceJudgeAgent: 过滤相关性",
                    "SynthesizerAgent: 生成摘要"
                ],
                "parameters": {
                    "search_type": "semantic",  # 总结任务侧重语义覆盖
                    "max_results": 5            # 少量高质量片段即可
                }
            }

        # 意图 2：比较/对比类
        elif any(keyword in question_lower for keyword in ['比较', '对比', '区别']):
            return {
                "intent": "comparison",
                "plan": [
                    "RetrieverAgent: 检索相关文档片段",
                    "RelevanceJudgeAgent: 过滤相关性",
                    "SynthesizerAgent: 生成对比分析",
                    "FactCheckerAgent: 验证内容一致性"  # 对比任务易出错，增加事实核查
                ],
                "parameters": {
                    "search_type": "hybrid",    # 混合检索，兼顾语义和关键词
                    "max_results": 10           # 对比需要更全面的素材
                }
            }

        # 意图 3：计算/统计类
        elif any(keyword in question_lower for keyword in ['计算', '统计', '数字']):
            return {
                "intent": "calculation",
                "plan": [
                    "RetrieverAgent: 检索含有数字的文档片段",
                    "RelevanceJudgeAgent: 过滤相关性",
                    "SynthesizerAgent: 生成计算结果",
                    "FactCheckerAgent: 验证计算准确性"  # 计算结果必须核查
                ],
                "parameters": {
                    "search_type": "bm25",      # BM25 对数字、专有名词更精准
                    "max_results": 3            # 精准召回少量片段即可
                }
            }

        # 默认意图：普通问答
        else:
            return {
                "intent": "general_question",
                "plan": [
                    "RetrieverAgent: 混合检索文档片段",
                    "RelevanceJudgeAgent: 过滤相关性",
                    "SynthesizerAgent: 生成答案草稿",
                    "FactCheckerAgent: 验证事实准确性"
                ],
                "parameters": {
                    "search_type": "hybrid",    # 默认采用混合检索，鲁棒性最好
                    "max_results": 5            # 适中的召回数量
                }
            }

    def get_intent_description(self, intent: str) -> str:
        """
        获取意图的中文描述

        辅助方法，用于将意图标识符映射为人类可读的描述文本，
        便于日志记录、前端展示或调试。

        参数：
            intent (str): 意图标识符（如 "summarization"）。

        返回：
            str: 对应的中文描述，若意图未知则返回 "未知任务"。
        """
        descriptions = {
            "summarization": "文档总结任务",
            "comparison": "文档对比任务",
            "calculation": "数据计算任务",
            "general_question": "普通问答任务"
        }
        return descriptions.get(intent, "未知任务")