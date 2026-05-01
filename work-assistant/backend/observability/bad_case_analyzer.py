#!/usr/bin/env python3
"""
系统可观测性模块 - 错误案例分析器

本模块负责对系统运行过程中产生的错误案例进行聚合分析，识别高频错误类型、
追踪错误趋势，并生成改进建议。它是系统可观测性体系中的重要组成部分，
用于辅助开发和运维人员快速定位问题、评估系统健康度。

主要类：
    BadCaseAnalyzer: 错误案例分析器，依赖于 MetricsCollector 获取原始错误数据。
"""

import json
from datetime import datetime
from typing import Dict, Any, List
from backend.observability.metrics_collector import MetricsCollector


class BadCaseAnalyzer:
    """
    错误案例分析器

    对 MetricsCollector 中收集的错误案例（Bad Cases）进行二次分析，
    提供错误分类统计、趋势识别、模式挖掘和报告生成功能。

    核心能力：
        1. 分析最近的错误案例，统计各错误类型的出现频次。
        2. 获取全局错误统计信息，包括错误类型分布、高频错误消息等。
        3. 识别特定错误类型的发生模式（如集中在某个时间段或特定输入）。
        4. 生成包含统计、趋势、建议的综合性分析报告。

    依赖：
        - MetricsCollector: 负责存储和提供原始错误案例数据的底层收集器。

    属性：
        metrics_collector (MetricsCollector): 注入的指标收集器实例。
    """

    def __init__(self, metrics_collector: MetricsCollector):
        """
        初始化错误案例分析器

        参数：
            metrics_collector (MetricsCollector): 已初始化的指标收集器对象，
                                                  本分析器将基于其中的数据进行分析。
        """
        self.metrics_collector = metrics_collector

    def analyze_bad_cases(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        分析最近的错误案例

        从 MetricsCollector 中获取指定数量的最近错误案例，对其进行分类计数，
        并返回带有累计频率信息的案例列表。

        参数：
            limit (int): 要分析的最近错误案例数量，默认 10。

        返回：
            List[Dict[str, Any]]: 分析后的错误案例列表，每个元素包含：
                - trace_id (str): 追踪 ID，用于关联请求链路。
                - error_type (str): 错误类型（如 "timeout", "value_error"）。
                - error_message (str): 原始错误消息。
                - timestamp (str): 错误发生时间（ISO 格式）。
                - frequency (int): 截至当前案例，该错误类型在本次分析批次中的累计出现次数。

        实现细节：
            遍历错误案例时，动态维护 error_types 字典记录各类型计数，
            并将当前累计次数作为 frequency 字段附加到返回数据中。
        """
        # 从指标收集器中获取最近的错误案例
        bad_cases = self.metrics_collector.get_bad_cases(limit)

        analysis = []
        error_types = {}  # 用于统计本批次中各错误类型的出现次数

        for case in bad_cases:
            error_type = case.get("error_type", "unknown")
            # 更新错误类型计数
            if error_type not in error_types:
                error_types[error_type] = 0
            error_types[error_type] += 1

            # 构建分析条目，附加当前类型的累计频率
            analysis.append({
                "trace_id": case["trace_id"],
                "error_type": error_type,
                "error_message": case["error_message"],
                "timestamp": case["timestamp"],
                "frequency": error_types[error_type]  # 当前该类型已出现的总次数
            })

        return analysis

    def get_error_statistics(self) -> Dict[str, Any]:
        """
        获取全局错误统计信息

        基于较大样本量（最多 1000 条）的错误案例，统计错误类型的分布、
        高频错误消息等汇总指标。

        返回：
            Dict[str, Any]: 包含以下字段的统计字典：
                - total_bad_cases (int): 统计样本的总错误数。
                - error_types (Dict[str, int]): 各错误类型的出现次数。
                - daily_trend (Dict): 每日错误趋势（当前为占位字段，未实现）。
                - top_error_messages (List[str]): 出现频率最高的前 10 条错误消息。

        注意：
            daily_trend 字段为预留扩展点，实际可按时间戳聚合实现日趋势分析。
        """
        # 获取最近 1000 条错误案例作为统计样本
        bad_cases = self.metrics_collector.get_bad_cases(1000)

        error_stats = {
            "total_bad_cases": len(bad_cases),
            "error_types": {},
            "daily_trend": {},          # 预留字段，可扩展实现按日聚合
            "top_error_messages": []
        }

        # 1. 统计错误类型分布
        type_counts = {}
        for case in bad_cases:
            error_type = case.get("error_type", "unknown")
            if error_type not in type_counts:
                type_counts[error_type] = 0
            type_counts[error_type] += 1

        error_stats["error_types"] = type_counts

        # 2. 统计高频错误消息（Top 10）
        message_counts = {}
        for case in bad_cases:
            message = case.get("error_message", "")
            if message not in message_counts:
                message_counts[message] = 0
            message_counts[message] += 1

        # 按出现次数降序排序，取前 10 个消息文本
        sorted_messages = sorted(message_counts.items(), key=lambda x: x[1], reverse=True)
        error_stats["top_error_messages"] = [msg[0] for msg in sorted_messages[:10]]

        return error_stats

    def identify_pattern(self, error_type: str) -> List[Dict[str, Any]]:
        """
        识别特定错误类型的发生模式

        筛选出指定错误类型的所有案例（基于最近 1000 条样本），
        便于人工或后续算法分析该类型错误的共同特征（如是否集中在某类输入）。

        参数：
            error_type (str): 要筛选的错误类型（如 "timeout"）。

        返回：
            List[Dict[str, Any]]: 匹配该错误类型的所有错误案例原始数据列表。
        """
        # 获取足够大的样本池
        bad_cases = self.metrics_collector.get_bad_cases(1000)
        pattern_cases = []

        for case in bad_cases:
            if case.get("error_type") == error_type:
                pattern_cases.append(case)

        return pattern_cases

    def generate_report(self) -> Dict[str, Any]:
        """
        生成综合性错误分析报告

        聚合统计信息、近期案例、趋势错误和改进建议，输出一份结构化的分析报告。
        该报告可用于定时巡检、告警推送或人工复盘。

        返回：
            Dict[str, Any]: 包含以下部分的报告字典：
                - report_generated_at (str): 报告生成时间（UTC ISO 格式）。
                - error_statistics (Dict): 全局错误统计信息（来自 get_error_statistics）。
                - recent_bad_cases (List): 最近 10 条错误案例的详细分析。
                - trending_errors (List): 近期高频错误趋势（来自 _get_trending_errors）。
                - recommendations (List[str]): 基于统计信息生成的改进建议列表。
        """
        # 获取基础统计数据
        stats = self.get_error_statistics()
        # 获取最近 20 条案例的详细分析
        recent_cases = self.analyze_bad_cases(20)

        report = {
            "report_generated_at": datetime.utcnow().isoformat(),
            "error_statistics": stats,
            "recent_bad_cases": recent_cases[:10],          # 只保留前 10 条
            "trending_errors": self._get_trending_errors(),
            "recommendations": self._generate_recommendations(stats)
        }

        return report

    def _get_trending_errors(self) -> List[Dict[str, Any]]:
        """
        获取趋势错误（近期高频出现的错误）

        基于最近 50 条错误案例，统计各错误消息的出现次数，
        返回出现频率最高的前 5 条作为“趋势错误”。

        返回：
            List[Dict[str, Any]]: 趋势错误列表，每项包含：
                - message (str): 错误消息文本。
                - count (int): 在最近 50 条案例中的出现次数。
        """
        # 获取最近 50 条错误案例
        bad_cases = self.metrics_collector.get_bad_cases(50)
        error_counts = {}

        for case in bad_cases:
            message = case.get("error_message", "")
            if message not in error_counts:
                error_counts[message] = 0
            error_counts[message] += 1

        # 按计数降序排序，取前 5 个
        sorted_errors = sorted(error_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        return [{"message": msg, "count": count} for msg, count in sorted_errors]

    def _generate_recommendations(self, stats: Dict[str, Any]) -> List[str]:
        """
        根据统计信息生成改进建议

        基于错误统计数据的特征，生成启发式的优化建议。
        当前为简单规则实现，实际可扩展为调用 LLM 进行根因分析。

        参数：
            stats (Dict[str, Any]): 由 get_error_statistics 返回的统计数据。

        返回：
            List[str]: 针对当前错误状况的改进建议字符串列表。
        """
        recommendations = []

        # 若存在任何错误案例，给出通用提示
        if stats["total_bad_cases"] > 0:
            recommendations.append("系统存在错误案例，需要优化")

            # 提取错误类型字典（注意 stats 结构中包含 error_statistics 嵌套）
            error_types = stats.get("error_types", {})

            # 检查是否有超时相关错误
            if "timeout" in error_types:
                recommendations.append("出现超时错误，需要优化性能或增加超时时间")

            # 检查是否有模型加载错误
            if "model_load" in error_types:
                recommendations.append("模型加载错误较多，建议优化模型加载逻辑")

        return recommendations