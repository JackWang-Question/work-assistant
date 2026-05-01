#!/usr/bin/env python3
"""
系统可观测性模块 - 指标收集器

本模块负责收集和持久化系统运行过程中产生的各类可观测数据，
包括性能指标、请求轨迹和错误案例。它是整个可观测性体系的数据基础层，
为上层分析器（如 BadCaseAnalyzer）和监控仪表板提供数据支撑。

主要类：
    MetricsCollector: 系统指标收集器，基于 SQLite 实现轻量级持久化。
"""

import sqlite3
import json
from datetime import datetime
from typing import Dict, Any, List
import os


class MetricsCollector:
    """
    系统指标收集器

    提供统一的接口来记录系统运行时的三类核心数据：
        1. 指标（Metrics）：任意的数值或结构化数据，用于统计和趋势分析。
        2. 轨迹（Traces）：单个请求的完整执行链路信息，包括耗时、状态、问题等。
        3. 错误案例（Bad Cases）：请求失败时的详细错误上下文，用于后续复盘。

    基于 SQLite 作为存储引擎，轻量且无需外部依赖，适合中小规模部署。

    属性：
        db_path (str): SQLite 数据库文件的路径。
    """

    def __init__(self, db_path: str = None):
        """
        初始化指标收集器

        参数：
            db_path (str): 数据库文件路径，默认使用配置中的路径。
        """
        # 使用配置中的绝对路径
        if db_path is None:
            from backend.config.paths import METRICS_DB_PATH
            db_path = str(METRICS_DB_PATH)
        self.db_path = db_path
        # 确保数据库和表结构已初始化
        self.init_database()

    def init_database(self):
        """
        初始化数据库表结构

        创建三张核心数据表：
            - metrics：通用指标表，存储任意类型的指标数据。
            - traces：请求轨迹表，记录每个请求的完整生命周期。
            - bad_cases：错误案例表，专门存储失败的请求详情。

        表结构说明：
            metrics:
                - id: 自增主键
                - timestamp: 记录时间（ISO 格式）
                - metric_type: 指标类型（如 "request_count", "token_usage"）
                - value: 指标值（JSON 字符串，支持复杂结构）
                - metadata: 附加元数据（JSON 字符串）

            traces:
                - id: 自增主键
                - trace_id: 全局唯一的轨迹标识符
                - start_time: 请求开始时间
                - end_time: 请求结束时间（可为空）
                - status: 执行状态（如 "completed", "error", "pending"）
                - duration: 执行耗时（秒）
                - question: 用户问题
                - error: 错误信息（若发生错误）

            bad_cases:
                - id: 自增主键
                - trace_id: 关联的轨迹 ID
                - error_type: 错误类型（如 "timeout", "api_error"）
                - error_message: 详细错误消息
                - timestamp: 错误发生时间
                - context: 错误上下文（JSON 字符串，如当时的输入参数）
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 创建通用指标表
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS metrics (
                                                              id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                              timestamp TEXT,
                                                              metric_type TEXT,
                                                              value TEXT,
                                                              metadata TEXT
                       )
                       ''')

        # 创建请求轨迹表
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS traces (
                                                             id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                             trace_id TEXT UNIQUE,
                                                             start_time TEXT,
                                                             end_time TEXT,
                                                             status TEXT,
                                                             duration REAL,
                                                             question TEXT,
                                                             error TEXT
                       )
                       ''')

        # 创建错误案例表
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS bad_cases (
                                                                id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                trace_id TEXT,
                                                                error_type TEXT,
                                                                error_message TEXT,
                                                                timestamp TEXT,
                                                                context TEXT
                       )
                       ''')

        conn.commit()
        conn.close()

    def record_metric(self, metric_type: str, value: Any, metadata: Dict[str, Any] = None):
        """
        记录一条通用指标

        适用于记录任意可量化的系统状态，如并发数、内存占用、Token 消耗等。

        参数：
            metric_type (str): 指标类型标识，用于分类查询（如 "token_usage"）。
            value (Any): 指标值，可以是数字、字符串或复杂结构（会被 JSON 序列化）。
            metadata (Dict[str, Any], optional): 附加元数据，如标签、维度信息。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
                       INSERT INTO metrics (timestamp, metric_type, value, metadata)
                       VALUES (?, ?, ?, ?)
                       ''', (
                           datetime.utcnow().isoformat(),
                           metric_type,
                           json.dumps(value),                     # 统一转为 JSON 字符串存储
                           json.dumps(metadata) if metadata else None
                       ))

        conn.commit()
        conn.close()

    def record_trace(self, trace_id: str, start_time: str, end_time: str = None,
                     status: str = "completed", duration: float = 0.0,
                     question: str = "", error: str = None):
        """
        记录一条请求执行轨迹

        通常在一个请求的生命周期中调用两次：
            - 开始时：记录 start_time，状态可设为 "pending"。
            - 结束时：更新 end_time、duration 和最终状态。

        使用 INSERT OR REPLACE 语法，若 trace_id 已存在则更新记录，
        方便实现“先创建，后更新”的模式。

        参数：
            trace_id (str): 全局唯一的轨迹标识符（建议使用 UUID）。
            start_time (str): 请求开始时间（ISO 格式字符串）。
            end_time (str, optional): 请求结束时间。
            status (str): 执行状态，如 "completed", "error", "pending"。默认 "completed"。
            duration (float): 执行耗时（秒），默认 0.0。
            question (str): 用户原始问题，用于问题追踪。
            error (str, optional): 错误详情（若发生错误）。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO traces
            (trace_id, start_time, end_time, status, duration, question, error)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (trace_id, start_time, end_time, status, duration, question, error))

        conn.commit()
        conn.close()

    def record_bad_case(self, trace_id: str, error_type: str, error_message: str,
                        context: Dict[str, Any] = None):
        """
        记录一个错误案例（Bad Case）

        当请求处理失败或结果质量严重不达标时，调用此方法将错误详情持久化，
        以便后续通过 BadCaseAnalyzer 进行分析。

        参数：
            trace_id (str): 关联的轨迹 ID，用于串联请求上下文。
            error_type (str): 错误类型分类，如 "timeout", "model_error", "low_relevance"。
            error_message (str): 具体的错误描述或异常消息。
            context (Dict[str, Any], optional): 发生错误时的上下文信息，如检索参数、模型配置等。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
                       INSERT INTO bad_cases (trace_id, error_type, error_message, timestamp, context)
                       VALUES (?, ?, ?, ?, ?)
                       ''', (
                           trace_id,
                           error_type,
                           error_message,
                           datetime.utcnow().isoformat(),
                           json.dumps(context) if context else None
                       ))

        conn.commit()
        conn.close()

    def get_system_metrics(self) -> Dict[str, Any]:
        """
        获取系统级别的汇总指标

        基于 traces 表计算总请求数、成功率、失败率、平均耗时等关键健康度指标。

        返回：
            Dict[str, Any]: 包含以下字段的字典：
                - total_traces (int): 历史总请求数。
                - successful_traces (int): 成功的请求数。
                - failed_traces (int): 失败的请求数。
                - avg_duration (float): 所有已完成请求的平均耗时（秒）。
                - timestamp (str): 快照生成时间。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 总轨迹数
        cursor.execute('SELECT COUNT(*) FROM traces')
        total_traces = cursor.fetchone()[0]

        # 成功轨迹数（状态为 "completed"）
        cursor.execute('SELECT COUNT(*) FROM traces WHERE status = "completed"')
        successful_traces = cursor.fetchone()[0]

        # 失败轨迹数（状态为 "error"）
        cursor.execute('SELECT COUNT(*) FROM traces WHERE status = "error"')
        failed_traces = cursor.fetchone()[0]

        # 平均执行时间（仅计算有 duration 值的记录）
        cursor.execute('SELECT AVG(duration) FROM traces WHERE duration IS NOT NULL')
        avg_duration = cursor.fetchone()[0] or 0.0

        conn.close()

        return {
            "total_traces": total_traces,
            "successful_traces": successful_traces,
            "failed_traces": failed_traces,
            "avg_duration": avg_duration,
            "timestamp": datetime.utcnow().isoformat()
        }

    def get_recent_traces(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取最近的请求轨迹列表

        按开始时间倒序排列，返回最近的若干条轨迹记录，用于实时监控面板。

        参数：
            limit (int): 返回的最大记录数，默认 10。

        返回：
            List[Dict[str, Any]]: 轨迹记录列表，每个元素包含 trace_id、起止时间、
                                  状态、耗时、问题、错误信息等字段。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
                       SELECT trace_id, start_time, end_time, status, duration, question, error
                       FROM traces
                       ORDER BY start_time DESC
                           LIMIT ?
                       ''', (limit,))

        rows = cursor.fetchall()
        traces = []
        for row in rows:
            traces.append({
                "trace_id": row[0],
                "start_time": row[1],
                "end_time": row[2],
                "status": row[3],
                "duration": row[4],
                "question": row[5],
                "error": row[6]
            })

        conn.close()
        return traces

    def get_trace_by_id(self, trace_id: str) -> Dict[str, Any]:
        """
        根据 trace_id 获取单条轨迹详情

        参数：
            trace_id (str): 轨迹唯一标识符。

        返回：
            Dict[str, Any]: 轨迹详情，包含 trace_id、起止时间、状态、耗时、问题等。
                          如果未找到，返回 None。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT trace_id, start_time, end_time, status, duration, question, error
            FROM traces
            WHERE trace_id = ?
        ''', (trace_id,))

        row = cursor.fetchone()
        conn.close()

        if row is None:
            return None

        return {
            "trace_id": row[0],
            "start_time": row[1],
            "end_time": row[2],
            "status": row[3],
            "duration": row[4],
            "question": row[5],
            "error": row[6]
        }

    def get_bad_cases(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取最近的错误案例列表

        按发生时间倒序排列，返回最近的若干条错误案例，供分析器调用。

        参数：
            limit (int): 返回的最大记录数，默认 10。

        返回：
            List[Dict[str, Any]]: 错误案例列表，每个元素包含 trace_id、错误类型、
                                  错误消息、时间戳、上下文字段。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
                       SELECT trace_id, error_type, error_message, timestamp, context
                       FROM bad_cases
                       ORDER BY timestamp DESC
                           LIMIT ?
                       ''', (limit,))

        rows = cursor.fetchall()
        bad_cases = []
        for row in rows:
            bad_cases.append({
                "trace_id": row[0],
                "error_type": row[1],
                "error_message": row[2],
                "timestamp": row[3],
                "context": json.loads(row[4]) if row[4] else None
            })

        conn.close()
        return bad_cases