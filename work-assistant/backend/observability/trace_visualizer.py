#!/usr/bin/env python3
"""
系统可观测性模块 - 轨迹可视化器

本模块提供了将单个请求的执行轨迹（Trace）转换为可视化友好格式的能力。
通过整合 MetricsCollector 中的原始轨迹数据，生成包含详细步骤、性能指标
和摘要信息的报告，便于开发人员和运维人员直观理解请求在系统内部的流转过程。

主要类：
    TraceVisualizer: 执行轨迹可视化器，负责组装和格式化轨迹信息。
"""

import json
from datetime import datetime
from typing import Dict, Any, List
from backend.observability.metrics_collector import MetricsCollector


class TraceVisualizer:
    """
    执行轨迹可视化器

    对 MetricsCollector 中存储的请求轨迹进行二次加工，输出结构化的可视化数据。
    主要用于前端展示请求链路图、火焰图或详细的执行步骤列表。

    核心能力：
        1. 根据 trace_id 检索并组装单个轨迹的完整信息（包括模拟的执行步骤）。
        2. 生成包含摘要、步骤详情和性能指标的轨迹报告。
        3. 获取最近请求的时间线摘要，用于概览面板。

    依赖：
        - MetricsCollector: 提供原始轨迹数据的查询接口。

    属性：
        metrics_collector (MetricsCollector): 注入的指标收集器实例。
    """

    def __init__(self, metrics_collector: MetricsCollector):
        """
        初始化轨迹可视化器

        参数：
            metrics_collector (MetricsCollector): 已初始化的指标收集器对象。
        """
        self.metrics_collector = metrics_collector

    def visualize_trace(self, trace_id: str) -> Dict[str, Any]:
        """
        可视化单个执行轨迹

        根据给定的 trace_id，从 MetricsCollector 中检索对应的轨迹记录，
        并补充模拟的执行步骤信息，返回适合前端渲染的结构化数据。

        参数：
            trace_id (str): 要查询的轨迹唯一标识符。

        返回：
            Dict[str, Any] 或 None: 如果找到轨迹，返回包含以下字段的字典：
                - trace_id (str): 轨迹 ID。
                - start_time (str): 开始时间。
                - end_time (str): 结束时间。
                - status (str): 执行状态。
                - duration (float): 总耗时（秒）。
                - question (str): 用户问题。
                - steps (List[Dict]): 该轨迹包含的执行步骤列表（当前为模拟数据）。
            如果未找到对应轨迹，返回 None。

        注意：
            当前实现通过获取最近 100 条轨迹并在内存中查找 trace_id，
            效率较低。生产环境应在 MetricsCollector 中增加按 trace_id
            直接查询的方法。
        """
        # 获取最近 100 条轨迹（模拟检索池）
        traces = self.metrics_collector.get_recent_traces(100)
        for trace in traces:
            if trace["trace_id"] == trace_id:
                # 找到目标轨迹，组装可视化数据
                return {
                    "trace_id": trace_id,
                    "start_time": trace["start_time"],
                    "end_time": trace["end_time"],
                    "status": trace["status"],
                    "duration": trace["duration"],
                    "question": trace["question"],
                    "steps": self._get_steps_for_trace(trace_id)  # 补充步骤信息
                }
        return None

    def _get_steps_for_trace(self, trace_id: str) -> List[Dict[str, Any]]:
        """
        获取轨迹的执行步骤（当前为模拟数据）

        在实际系统中，每个 Agent 的执行信息（如开始/结束时间、状态、耗时）
        应该被单独记录并关联到 trace_id。当前方法返回固定的模拟步骤，
        用于演示可视化效果。

        参数：
            trace_id (str): 轨迹 ID（未使用，为未来扩展预留）。

        返回：
            List[Dict[str, Any]]: 执行步骤列表，每个步骤包含：
                - agent (str): 执行的 Agent 名称。
                - status (str): 步骤状态（如 "completed"）。
                - duration (float): 该步骤耗时（秒）。
                - timestamp (str): 步骤发生时间（ISO 格式）。

        扩展建议：
            可在 MetricsCollector 中增加 step_events 表，并在各 Agent 的
            入口/出口处调用记录方法。届时本方法将从数据库读取真实步骤。
        """
        # 此处应该从数据库获取实际步骤
        # 为了演示，返回模拟数据
        return [
            {
                "agent": "TaskRouterAgent",
                "status": "completed",
                "duration": 0.123,
                "timestamp": datetime.utcnow().isoformat()
            },
            {
                "agent": "RetrieverAgent",
                "status": "completed",
                "duration": 0.456,
                "timestamp": datetime.utcnow().isoformat()
            },
            {
                "agent": "RelevanceJudgeAgent",
                "status": "completed",
                "duration": 0.089,
                "timestamp": datetime.utcnow().isoformat()
            },
            {
                "agent": "SynthesizerAgent",
                "status": "completed",
                "duration": 0.234,
                "timestamp": datetime.utcnow().isoformat()
            },
            {
                "agent": "FactCheckerAgent",
                "status": "completed",
                "duration": 0.156,
                "timestamp": datetime.utcnow().isoformat()
            }
        ]

    def generate_trace_report(self, trace_id: str) -> Dict[str, Any]:
        """
        生成轨迹报告

        在 visualize_trace 的基础上，进一步计算汇总性能指标，形成一份
        较为完整的单次请求分析报告，适用于详情页展示或导出。

        参数：
            trace_id (str): 轨迹 ID。

        返回：
            Dict[str, Any]: 包含以下部分的报告字典：
                - trace_id (str)
                - summary (Dict): 摘要信息（状态、总耗时、问题）。
                - detailed_steps (List): 详细步骤列表。
                - performance_metrics (Dict): 性能指标：
                    - total_duration (float): 总耗时。
                    - avg_step_duration (float): 平均步骤耗时。
                    - step_count (int): 步骤数量。
                - timestamp (str): 报告生成时间。

            如果轨迹未找到，返回 {"error": "轨迹未找到"}。
        """
        trace = self.visualize_trace(trace_id)
        if trace is None:
            return {"error": "轨迹未找到"}

        # 计算平均步骤耗时
        steps = trace["steps"]
        avg_step_duration = 0.0
        if steps:
            total_step_duration = sum(step["duration"] for step in steps)
            avg_step_duration = total_step_duration / len(steps)

        # 构建报告
        report = {
            "trace_id": trace_id,
            "summary": {
                "status": trace["status"],
                "duration": trace["duration"],
                "question": trace["question"]
            },
            "detailed_steps": steps,
            "performance_metrics": {
                "total_duration": trace["duration"],
                "avg_step_duration": avg_step_duration,
                "step_count": len(steps)
            },
            "timestamp": datetime.utcnow().isoformat()
        }

        return report

    def get_trace_timeline(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取轨迹时间线

        返回最近若干条请求的摘要信息，按时间倒序排列，适用于监控仪表板的
        实时请求流展示。

        参数：
            limit (int): 返回的最大记录数，默认 10。

        返回：
            List[Dict[str, Any]]: 时间线条目列表，每个条目包含：
                - timestamp (str): 请求开始时间。
                - trace_id (str): 轨迹 ID。
                - status (str): 执行状态。
                - question (str): 截断后的用户问题（最多 50 字符）。
        """
        traces = self.metrics_collector.get_recent_traces(limit)

        timeline = []
        for trace in traces:
            # 截断过长的问题文本，保持界面整洁
            question_preview = trace["question"]
            if len(question_preview) > 50:
                question_preview = question_preview[:50] + "..."

            timeline.append({
                "timestamp": trace["start_time"],
                "trace_id": trace["trace_id"],
                "status": trace["status"],
                "question": question_preview
            })

        return timeline