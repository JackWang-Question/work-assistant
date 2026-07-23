#!/usr/bin/env python3
"""
系统评估模块 - 离线评估器

本模块提供了对 RAG 系统进行离线批量评估的能力，将评估任务、样本数据、
各项指标持久化到 SQLite 数据库中，便于后续分析、对比和追踪。

主要类：
    OfflineEvaluator: 离线评估器，负责创建评估任务、记录样本、存储指标和查询历史结果。
"""

import sqlite3
import json
from datetime import datetime
from typing import Dict, Any, List
import os


class OfflineEvaluator:
    """
    离线评估器

    用于管理 RAG 系统的离线评估流程。它基于 SQLite 数据库存储以下信息：
        - 评估任务（evaluations）：记录每次评估的元信息（类型、起止时间、状态等）。
        - 评估样本（evaluation_samples）：记录每个测试问题的问答对及各项评分。
        - 评估指标（evaluation_metrics）：记录汇总级别的指标（如平均相关性、准确率等）。

    使用流程：
        1. 实例化 OfflineEvaluator，指定数据库路径。
        2. 调用 create_evaluation 创建一次评估任务，获得 evaluation_id。
        3. 对测试集中的每个问题，调用 add_sample 记录生成答案及评分。
        4. （可选）调用 add_metric 记录汇总指标。
        5. 调用 complete_evaluation 标记任务完成并保存汇总结果。
        6. 通过 get_evaluation_results 或 get_recent_evaluations 查询历史数据。

    属性：
        db_path (str): SQLite 数据库文件的路径。
    """

    def __init__(self, db_path: str = None):
        """
        初始化离线评估器

        参数：
            db_path (str): SQLite 数据库文件路径，默认使用配置中的路径。
                          如果文件不存在，会在首次操作时自动创建。

        功能：
            1. 保存数据库路径。
            2. 调用 init_database 方法初始化数据库表结构。
        """
        # 使用配置中的绝对路径
        if db_path is None:
            from backend.config.paths import EVALUATION_DB_PATH
            db_path = str(EVALUATION_DB_PATH)
        self.db_path = db_path
        # 确保数据库和表已创建
        self.init_database()

    def init_database(self):
        """
        初始化评估数据库

        创建三张核心数据表（如果不存在）：
            1. evaluations       - 评估任务主表
            2. evaluation_samples - 评估样本明细表
            3. evaluation_metrics - 评估指标表

        表结构说明：
            evaluations:
                - id: 自增主键
                - evaluation_id: 任务唯一标识（字符串）
                - evaluation_type: 评估类型（如 "accuracy", "relevance"）
                - start_time: 任务开始时间（ISO 格式）
                - end_time: 任务结束时间
                - status: 任务状态（started, completed, failed）
                - results: 汇总结果（JSON 字符串）
                - metadata: 任务元数据（JSON 字符串，如参数配置）

            evaluation_samples:
                - id: 自增主键
                - evaluation_id: 关联的评估任务 ID
                - question: 测试问题
                - expected_answer: 期望答案（标准答案）
                - actual_answer: 系统实际生成的答案
                - relevance_score: 相关性评分
                - accuracy_score: 准确性评分
                - timestamp: 样本记录时间

            evaluation_metrics:
                - id: 自增主键
                - evaluation_id: 关联的评估任务 ID
                - metric_name: 指标名称（如 "avg_relevance", "accuracy@5"）
                - value: 指标数值
                - description: 指标描述
                - timestamp: 记录时间
        """
        # 连接数据库（若文件不存在则自动创建）
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 创建评估记录表（主表）
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS evaluations (
                                                                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                  evaluation_id TEXT UNIQUE,
                                                                  evaluation_type TEXT,
                                                                  start_time TEXT,
                                                                  end_time TEXT,
                                                                  status TEXT,
                                                                  results TEXT,
                                                                  metadata TEXT
                       )
                       ''')

        # 创建评估样本表（明细表，每个测试样本一条记录）
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS evaluation_samples (
                                                                         id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                         evaluation_id TEXT,
                                                                         question TEXT,
                                                                         expected_answer TEXT,
                                                                         actual_answer TEXT,
                                                                         relevance_score FLOAT,
                                                                         accuracy_score FLOAT,
                                                                         faithfulness_score FLOAT,
                                                                         answer_relevancy_score FLOAT,
                                                                         context_precision_score FLOAT,
                                                                         context_recall_score FLOAT,
                                                                         contexts TEXT,
                                                                         timestamp TEXT
                       )
                       ''')

        # 兼容旧数据库：逐列添加新字段（忽略已存在列的错误）
        new_columns = [
            ("faithfulness_score", "FLOAT"),
            ("answer_relevancy_score", "FLOAT"),
            ("context_precision_score", "FLOAT"),
            ("context_recall_score", "FLOAT"),
            ("contexts", "TEXT"),
        ]
        for col_name, col_type in new_columns:
            try:
                cursor.execute(f'ALTER TABLE evaluation_samples ADD COLUMN {col_name} {col_type}')
            except sqlite3.OperationalError:
                pass  # 列已存在

        # 创建评估指标表（汇总指标表，如平均分、P@K 等）
        cursor.execute('''
                       CREATE TABLE IF NOT EXISTS evaluation_metrics (
                                                                         id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                         evaluation_id TEXT,
                                                                         metric_name TEXT,
                                                                         value FLOAT,
                                                                         description TEXT,
                                                                         timestamp TEXT
                       )
                       ''')

        # 提交事务并关闭连接
        conn.commit()
        conn.close()

    def create_evaluation(self, evaluation_type: str, metadata: Dict[str, Any] = None) -> str:
        """
        创建新的评估任务

        在数据库中插入一条新记录，状态为 "started"，并生成唯一的 evaluation_id。

        参数：
            evaluation_type (str): 评估类型，如 "full_rag_eval", "ab_test"。
            metadata (Dict[str, Any], optional): 任务相关的元数据，如模型参数、检索配置等。

        返回：
            str: 新创建的评估任务 ID，格式为 "eval_YYYYMMDD_HHMMSS_微秒"。

        示例 ID：
            "eval_20260420_153045_123456"
        """
        # 生成基于当前 UTC 时间的唯一 ID
        evaluation_id = f"eval_{datetime.utcnow().strftime('%Y%m%d_%H%M%S_%f')}"

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 插入新任务记录，状态为 "started"
        cursor.execute('''
                       INSERT INTO evaluations (evaluation_id, evaluation_type, start_time, status, metadata)
                       VALUES (?, ?, ?, ?, ?)
                       ''', (
                           evaluation_id,
                           evaluation_type,
                           datetime.utcnow().isoformat(),
                           "started",
                           json.dumps(metadata) if metadata else None
                       ))

        conn.commit()
        conn.close()

        return evaluation_id

    def add_sample(self, evaluation_id: str, question: str, expected_answer: str,
                   actual_answer: str, relevance_score: float = 0.0, accuracy_score: float = 0.0):
        """添加评估样本（旧接口，委托给 add_ragas_sample）"""
        self.add_ragas_sample(
            evaluation_id=evaluation_id, question=question,
            expected_answer=expected_answer, actual_answer=actual_answer,
            relevance_score=relevance_score, accuracy_score=accuracy_score,
        )

    def add_ragas_sample(
        self,
        evaluation_id: str,
        question: str,
        expected_answer: str,
        actual_answer: str,
        relevance_score: float = 0.0,
        accuracy_score: float = 0.0,
        faithfulness_score: float = 0.0,
        answer_relevancy_score: float = 0.0,
        context_precision_score: float = 0.0,
        context_recall_score: float = 0.0,
        contexts: str = "",
    ):
        """添加评估样本（含 RAGAS 语义评估指标）"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
                       INSERT INTO evaluation_samples
                       (evaluation_id, question, expected_answer, actual_answer,
                        relevance_score, accuracy_score,
                        faithfulness_score, answer_relevancy_score,
                        context_precision_score, context_recall_score,
                        contexts, timestamp)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ''', (
                           evaluation_id, question, expected_answer, actual_answer,
                           relevance_score, accuracy_score,
                           faithfulness_score, answer_relevancy_score,
                           context_precision_score, context_recall_score,
                           contexts, datetime.utcnow().isoformat()
                       ))

        conn.commit()
        conn.close()

    def complete_evaluation(self, evaluation_id: str, results: Dict[str, Any]):
        """
        完成评估任务

        更新评估任务的状态为 "completed"，记录结束时间，并保存汇总结果 JSON。

        参数：
            evaluation_id (str): 要完成的评估任务 ID。
            results (Dict[str, Any]): 汇总结果字典，例如包含平均得分、总样本数等。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
                       UPDATE evaluations
                       SET end_time = ?, status = ?, results = ?
                       WHERE evaluation_id = ?
                       ''', (
                           datetime.utcnow().isoformat(),
                           "completed",
                           json.dumps(results),
                           evaluation_id
                       ))

        conn.commit()
        conn.close()

    def add_metric(self, evaluation_id: str, metric_name: str, value: float, description: str = ""):
        """
        添加评估指标

        向 evaluation_metrics 表中插入一条汇总级别的指标记录。
        可用于存储平均分、召回率、准确率等整体统计值。

        参数：
            evaluation_id (str): 所属评估任务的 ID。
            metric_name (str): 指标名称（如 "avg_relevance", "hit@5"）。
            value (float): 指标的数值。
            description (str, optional): 对指标的描述说明。
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
                       INSERT INTO evaluation_metrics (evaluation_id, metric_name, value, description, timestamp)
                       VALUES (?, ?, ?, ?, ?)
                       ''', (
                           evaluation_id,
                           metric_name,
                           value,
                           description,
                           datetime.utcnow().isoformat()
                       ))

        conn.commit()
        conn.close()

    def get_evaluation_results(self, evaluation_id: str) -> Dict[str, Any]:
        """
        获取评估结果

        根据评估任务 ID 查询并组装完整的评估数据，包括任务元信息、所有样本和所有指标。
        样本数据包含规则评估指标和 RAGAS 语义评估指标。

        参数：
            evaluation_id (str): 评估任务 ID。

        返回：
            Dict[str, Any] 或 None
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 1. 获取评估基础信息
        cursor.execute('SELECT * FROM evaluations WHERE evaluation_id = ?', (evaluation_id,))
        eval_row = cursor.fetchone()

        if not eval_row:
            conn.close()
            return None

        # 2. 获取该任务下的所有样本（明确指定列名）
        cursor.execute('''
                       SELECT id, evaluation_id, question, expected_answer, actual_answer,
                              relevance_score, accuracy_score,
                              faithfulness_score, answer_relevancy_score,
                              context_precision_score, context_recall_score,
                              contexts, timestamp
                       FROM evaluation_samples WHERE evaluation_id = ?
                       ''', (evaluation_id,))
        samples = cursor.fetchall()

        # 3. 获取该任务下的所有指标
        cursor.execute('SELECT * FROM evaluation_metrics WHERE evaluation_id = ?', (evaluation_id,))
        metrics = cursor.fetchall()

        conn.close()

        # 4. 构造返回字典
        results = {
            "evaluation_id": eval_row[1],
            "evaluation_type": eval_row[2],
            "start_time": eval_row[3],
            "end_time": eval_row[4],
            "status": eval_row[5],
            "results": json.loads(eval_row[6]) if eval_row[6] else None,
            "samples": [],
            "metrics": []
        }

        # 5. 组装样本数据（含 RAGAS 指标）
        for sample in samples:
            results["samples"].append({
                "id": sample[0],
                "question": sample[2],
                "expected_answer": sample[3],
                "actual_answer": sample[4],
                "relevance_score": sample[5],
                "accuracy_score": sample[6],
                "faithfulness_score": sample[7],
                "answer_relevancy_score": sample[8],
                "context_precision_score": sample[9],
                "context_recall_score": sample[10],
                "contexts": sample[11],
                "timestamp": sample[12]
            })

        # 6. 组装指标数据
        for metric in metrics:
            results["metrics"].append({
                "id": metric[0],
                "metric_name": metric[2],
                "value": metric[3],
                "description": metric[4],
                "timestamp": metric[5]
            })

        return results

    def get_recent_evaluations(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取最近的评估任务列表

        按开始时间降序排列，返回最近的若干条评估任务摘要信息。

        参数：
            limit (int): 返回的最大任务数量，默认 10。

        返回：
            List[Dict[str, Any]]: 评估任务摘要列表，每个元素包含：
                - evaluation_id (str)
                - evaluation_type (str)
                - start_time (str)
                - status (str)
                - results (dict or None)
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
                       SELECT evaluation_id, evaluation_type, start_time, status, results
                       FROM evaluations
                       ORDER BY start_time DESC
                           LIMIT ?
                       ''', (limit,))

        rows = cursor.fetchall()
        evaluations = []
        for row in rows:
            evaluations.append({
                "evaluation_id": row[0],
                "evaluation_type": row[1],
                "start_time": row[2],
                "status": row[3],
                "results": json.loads(row[4]) if row[4] else None
            })

        conn.close()
        return evaluations