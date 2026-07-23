from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Request
from fastapi.responses import JSONResponse
from typing import List, Dict, Any
import os
from pathlib import Path
import time
import uuid
import json
from datetime import datetime

# 从可观测性模块导入
from backend.observability.metrics_collector import MetricsCollector
from backend.observability.trace_visualizer import TraceVisualizer
from backend.observability.bad_case_analyzer import BadCaseAnalyzer

# 从评估模块导入
from backend.evaluation.offline_evaluator import OfflineEvaluator
from backend.evaluation.answer_evaluator import AnswerQualityEvaluator

# 从缓存模块导入
from backend.utils.cache import (
    query_cache, vector_cache, embedding_cache, document_cache,
    get_cache_stats, clear_all_caches
)

# 从安全模块导入
from backend.utils.security import (
    query_rate_limiter, upload_rate_limiter,
    validate_file_upload, sanitize_filename, validate_question_input,
    get_client_ip, check_request_security
)

# 用于存储轨迹信息的简单内存存储（实际项目中应使用数据库）
# 注意：此字典仅用于演示，重启服务后数据丢失，生产环境应持久化到数据库
trace_storage: Dict[str, Any] = {}

# ==================== 初始化可观测性组件 ====================

metrics_collector = MetricsCollector()                # 指标收集器，记录系统运行数据
trace_visualizer = TraceVisualizer(metrics_collector) # 轨迹可视化器，生成请求链路报告
bad_case_analyzer = BadCaseAnalyzer(metrics_collector) # 错误案例分析器

# ==================== 初始化评估组件 ====================

offline_evaluator = OfflineEvaluator()                # 离线评估器，管理评估任务和样本
answer_evaluator = AnswerQualityEvaluator()           # 答案质量评估器，量化答案质量

# 创建 APIRouter 实例，所有路由都将带有 /api/v1 前缀
router = APIRouter(prefix="/api/v1")


def create_response(status: str, message: str = "", data: Any = None) -> Dict[str, Any]:
    """
    创建统一的 API 响应格式

    为了保持接口一致性，所有端点都通过此函数构造返回的 JSON 结构。

    参数：
        status (str): 响应状态，通常为 "success" 或 "error"。
        message (str): 附加的说明信息，成功时可为空，失败时包含错误原因。
        data (Any): 响应携带的数据体，可以是字典、列表等任意 JSON 可序列化类型。

    返回：
        Dict[str, Any]: 包含以下字段的字典：
            - status (str)
            - message (str)
            - timestamp (str): UTC ISO 格式时间戳
            - data (Any, optional): 仅在 data 非 None 时出现
    """
    response = {
        "status": status,
        "message": message,
        "timestamp": datetime.utcnow().isoformat()
    }
    if data is not None:
        response["data"] = data
    return response


# =================== 核心业务 API ===================

@router.post("/upload")
async def upload_document(request: Request, file: UploadFile = File(...)):
    """
    上传文档并进行处理

    接收用户上传的文件，依次完成以下步骤：
        1. 验证文件安全性（类型、大小）
        2. 保存文件到本地 uploads 目录。
        3. 调用文档解析器提取文本内容。
        4. 调用知识库构建器将文本分块、生成向量并建立索引。

    参数：
        request: FastAPI 请求对象
        file (UploadFile): 上传的文件对象，支持 PDF、Word、TXT、图片等格式。

    返回：
        JSON 响应，包含处理结果和文件路径。
    """
    # 获取客户端 IP 并检查速率限制
    client_ip = get_client_ip(request)
    if not upload_rate_limiter.is_allowed(client_ip):
        raise HTTPException(
            status_code=429,
            detail="上传请求过于频繁，请稍后再试"
        )

    try:
        # 读取文件内容进行验证
        content = await file.read()
        await file.seek(0)  # 重置文件指针

        # 验证文件
        try:
            validate_file_upload(
                filename=file.filename,
                content_type=file.content_type,
                file_size=len(content),
                file_content=content
            )
        except Exception as e:
            return create_response("error", f"文件验证失败: {str(e)}")

        # 清理文件名
        safe_filename = sanitize_filename(file.filename)

        # 延迟导入组件以避免循环导入
        from backend.main import document_parser, knowledge_builder, file_handler
        from backend.utils.document_meta import document_meta_manager

        # 1. 保存上传文件
        file_path = await file_handler.save_file(file)

        # 保存文档元数据（原始文件名映射）
        stored_name = Path(file_path).name
        file_size = Path(file_path).stat().st_size
        document_meta_manager.add_document(
            stored_name=stored_name,
            original_name=file.filename,
            size=file_size
        )

        # 2. 文档解析
        parsed_data = document_parser.process(file_path)

        # 3. 知识库构建（分块、向量化、建立索引）
        result = knowledge_builder.build(parsed_data)

        # 4. 清除相关缓存（新文档入库后，旧缓存失效）
        query_cache.clear()
        vector_cache.clear()
        # 注意：不清除 embedding_cache，向量仍然有效

        return create_response(
            "success",
            "文档处理完成",
            {
                "file_path": file_path,
                "original_name": file.filename,
                "result": result
            }
        )
    except Exception as e:
        # 记录错误案例（trace_id 暂时使用 "unknown"，因为此时尚未生成）
        metrics_collector.record_bad_case(
            "unknown",
            "upload_error",
            str(e)
        )
        return create_response("error", str(e))


@router.get("/documents")
async def list_documents():
    """
    获取已上传文档列表

    返回文档列表，包含原始文件名、存储文件名、大小、上传时间。
    用于前端展示已上传的文档。
    """
    from backend.utils.document_meta import document_meta_manager
    from backend.config.paths import UPLOADS_DIR

    # 同步元数据与实际文件
    document_meta_manager.sync_with_uploads(UPLOADS_DIR)

    documents = document_meta_manager.list_documents()

    return create_response("success", "文档列表", {"documents": documents, "total": len(documents)})


@router.delete("/documents/{stored_name}")
async def delete_document(stored_name: str):
    """
    删除指定文档

    删除文档文件及其元数据，同时清理向量存储中的相关数据。

    参数：
        stored_name: 存储的文件名（UUID格式）
    """
    from pathlib import Path
    from backend.config.paths import UPLOADS_DIR
    from backend.utils.document_meta import document_meta_manager

    try:
        # 1. 获取文档元数据
        doc_meta = document_meta_manager.get_document(stored_name)
        if doc_meta is None:
            return create_response("error", "文档不存在")

        # 2. 删除文件
        file_path = UPLOADS_DIR / stored_name
        if file_path.exists():
            file_path.unlink()

        # 3. 删除元数据
        document_meta_manager.remove_document(stored_name)

        # 4. 清除缓存（内存操作，很快）
        query_cache.clear()
        vector_cache.clear()

        return create_response(
            "success",
            "文档删除成功",
            {
                "stored_name": stored_name,
                "original_name": doc_meta.get("original_name", stored_name)
            }
        )
    except Exception as e:
        return create_response("error", f"删除文档失败: {str(e)}")


@router.post("/query")
async def query_document(request: Request, question: str = Form(...)):
    """
    问答接口

    接收用户问题，执行完整的 RAG 流程（路由 → 检索 → 过滤 → 生成 → 核查），
    并记录完整的执行轨迹和性能指标。查询结果会被缓存以提高响应速度。

    参数：
        request: FastAPI 请求对象
        question (str): 用户输入的问题文本（通过表单字段提交）。

    返回：
        JSON 响应，包含：
            - answer (str): 最终答案
            - feedback (str): 事实核查的反馈信息
            - sources (List): 参考来源（相关切片列表）
            - trace_id (str): 本次请求的追踪 ID，可用于查询执行轨迹
            - cached (bool): 是否来自缓存
    """
    # 获取客户端 IP 并检查速率限制
    client_ip = get_client_ip(request)
    if not query_rate_limiter.is_allowed(client_ip):
        raise HTTPException(
            status_code=429,
            detail="查询请求过于频繁，请稍后再试"
        )

    # 验证问题输入
    try:
        validation_result = validate_question_input(question)
        question = validation_result['sanitized']
    except ValueError as e:
        return create_response("error", str(e))

    # 生成唯一的轨迹 ID，用于链路追踪
    trace_id = str(uuid.uuid4())

    start_time = datetime.utcnow()

    # 尝试从缓存获取查询结果
    cache_key = f"query:{question}"
    cached_result = query_cache.get(cache_key)
    if cached_result is not None:
        # 缓存命中，直接返回结果
        return JSONResponse(
            content=create_response(
                "success",
                "查询完成（来自缓存）",
                {
                    "answer": cached_result["answer"],
                    "feedback": cached_result["feedback"],
                    "sources": cached_result["sources"],
                    "trace_id": trace_id,
                    "cached": True
                }
            ),
            headers={"X-Cache-Status": "HIT"}
        )

    try:
        # 延迟导入组件以避免循环导入
        from backend.main import (
            task_router,
            retriever,
            relevance_judge,
            synthesizer,
            fact_checker
        )

        # 初始化轨迹数据结构（存储在内存中）
        trace_data = {
            "trace_id": trace_id,
            "start_time": start_time.isoformat(),
            "steps": [],          # 将记录每个 Agent 的执行耗时和状态
            "question": question,
            "cached": False
        }
        trace_storage[trace_id] = trace_data

        # ---------- 步骤 1：意图识别和路径规划 ----------
        step_start_time = time.time()
        task_plan = task_router.route(question)
        duration = time.time() - step_start_time
        trace_data["steps"].append({
            "agent": "TaskRouterAgent",
            "status": "completed",
            "duration": duration,
            "timestamp": datetime.utcnow().isoformat()
        })

        # ---------- 步骤 2：检索候选切片 ----------
        step_start_time = time.time()
        candidates = retriever.retrieve(question, task_plan["parameters"])
        duration = time.time() - step_start_time
        trace_data["steps"].append({
            "agent": "RetrieverAgent",
            "status": "completed",
            "duration": duration,
            "timestamp": datetime.utcnow().isoformat()
        })

        # ---------- 步骤 3：相关性判断与过滤 ----------
        step_start_time = time.time()
        relevant_chunks = relevance_judge.judge(question, candidates)
        duration = time.time() - step_start_time
        trace_data["steps"].append({
            "agent": "RelevanceJudgeAgent",
            "status": "completed",
            "duration": duration,
            "timestamp": datetime.utcnow().isoformat()
        })

        # ---------- 步骤 4：生成答案草稿 ----------
        step_start_time = time.time()
        draft = synthesizer.synthesize(question, relevant_chunks)
        duration = time.time() - step_start_time
        trace_data["steps"].append({
            "agent": "SynthesizerAgent",
            "status": "completed",
            "duration": duration,
            "timestamp": datetime.utcnow().isoformat()
        })

        # ---------- 步骤 5：事实核查 ----------
        step_start_time = time.time()
        final_answer, feedback = fact_checker.check(draft, relevant_chunks)
        duration = time.time() - step_start_time
        trace_data["steps"].append({
            "agent": "FactCheckerAgent",
            "status": "completed",
            "duration": duration,
            "timestamp": datetime.utcnow().isoformat()
        })

        # 记录请求结束时间
        end_time = datetime.utcnow()
        trace_data["end_time"] = end_time.isoformat()

        # 将完整轨迹信息持久化到指标收集器
        total_duration = (end_time - start_time).total_seconds()
        metrics_collector.record_trace(
            trace_id,
            start_time.isoformat(),
            end_time.isoformat(),
            "completed",
            total_duration,
            question
        )

        # 缓存查询结果
        query_cache.set(cache_key, {
            "answer": final_answer,
            "feedback": feedback,
            "sources": relevant_chunks
        })

        return JSONResponse(
            content=create_response(
                "success",
                "查询完成",
                {
                    "answer": final_answer,
                    "feedback": feedback,
                    "sources": relevant_chunks,
                    "trace_id": trace_id,
                    "cached": False
                }
            ),
            headers={"X-Cache-Status": "MISS"}
        )
    except Exception as e:
        # 发生异常时，记录错误轨迹和错误案例
        end_time = datetime.utcnow()
        error_duration = (end_time - start_time).total_seconds()

        metrics_collector.record_trace(
            trace_id,
            start_time.isoformat(),
            end_time.isoformat(),
            "error",
            error_duration,
            question,
            str(e)
        )

        metrics_collector.record_bad_case(
            trace_id,
            "query_error",
            str(e)
        )

        return create_response("error", str(e))


# =================== 可观测性相关 API ===================

@router.get("/metrics")
async def get_metrics():
    """
    获取系统汇总指标

    返回基于历史轨迹计算的系统健康度数据，如总请求数、成功率、平均耗时等。

    返回：
        JSON 响应，data 字段包含 system_metrics 字典。
    """
    system_metrics = metrics_collector.get_system_metrics()
    return create_response("success", "指标获取成功", system_metrics)


@router.get("/trace/{trace_id}")
async def get_trace(trace_id: str):
    """
    根据 trace_id 获取执行轨迹原始数据

    优先从内存 trace_storage 中查找，若未找到则从数据库查询。

    参数：
        trace_id (str): 轨迹唯一标识符。

    返回：
        JSON 响应，data 字段包含轨迹的完整步骤、耗时等信息。
    """
    # 先从内存查找（包含详细步骤）
    trace_data = trace_storage.get(trace_id)

    if trace_data:
        return create_response("success", "轨迹获取成功（来自内存）", trace_data)

    # 内存未找到，从数据库查找
    db_trace = metrics_collector.get_trace_by_id(trace_id)

    if db_trace:
        # 数据库有记录但没有详细步骤
        trace_data = {
            "trace_id": db_trace["trace_id"],
            "start_time": db_trace["start_time"],
            "end_time": db_trace["end_time"],
            "status": db_trace["status"],
            "duration": db_trace["duration"],
            "question": db_trace["question"],
            "error": db_trace["error"],
            "steps": [],  # 详细步骤数据在内存中，数据库不存储
            "message": "详细步骤数据已丢失（服务重启），仅保留基本信息"
        }
        return create_response("success", "轨迹获取成功（来自数据库）", trace_data)

    # 数据库也没找到
    raise HTTPException(status_code=404, detail="轨迹未找到")


@router.get("/trace/visualize/{trace_id}")
async def visualize_trace(trace_id: str):
    """
    获取轨迹的可视化报告

    调用 TraceVisualizer 生成包含摘要、步骤详情和性能指标的结构化报告。

    参数：
        trace_id (str): 轨迹唯一标识符。

    返回：
        JSON 响应，data 字段为可视化报告。
    """
    try:
        report = trace_visualizer.generate_trace_report(trace_id)
        if "error" in report:
            raise HTTPException(status_code=404, detail=report["error"])
        return create_response("success", "轨迹可视化成功", report)
    except Exception as e:
        return create_response("error", f"可视化失败: {str(e)}")


@router.get("/bad-cases")
async def get_bad_cases(limit: int = 10):
    """
    获取最近的错误案例分析列表

    参数：
        limit (int): 返回的最大案例数量，默认 10。

    返回：
        JSON 响应，data 字段为分析后的错误案例列表。
    """
    try:
        bad_cases = bad_case_analyzer.analyze_bad_cases(limit)
        return create_response("success", "错误案例获取成功", bad_cases)
    except Exception as e:
        return create_response("error", f"获取错误案例失败: {str(e)}")


@router.get("/bad-cases/stats")
async def get_bad_cases_stats():
    """
    获取错误案例的统计信息

    返回错误类型分布、高频错误消息等汇总数据。
    """
    try:
        stats = bad_case_analyzer.get_error_statistics()
        return create_response("success", "统计信息获取成功", stats)
    except Exception as e:
        return create_response("error", f"获取统计信息失败: {str(e)}")


@router.get("/bad-cases/report")
async def get_bad_cases_report():
    """
    获取错误案例综合分析报告

    包含统计信息、近期趋势和改进建议。
    """
    try:
        report = bad_case_analyzer.generate_report()
        return create_response("success", "报告生成成功", report)
    except Exception as e:
        return create_response("error", f"生成报告失败: {str(e)}")


# =================== 评估系统 API ===================

@router.post("/evaluation/create")
async def create_evaluation(evaluation_type: str = Form(...), metadata: str = Form("")):
    """
    创建一次离线评估任务

    参数：
        evaluation_type (str): 评估类型（如 "accuracy", "relevance"）。
        metadata (str): JSON 字符串，包含任务元数据（如模型参数）。

    返回：
        JSON 响应，data 包含新生成的 evaluation_id。
    """
    try:
        metadata_dict = json.loads(metadata) if metadata else {}
        evaluation_id = offline_evaluator.create_evaluation(evaluation_type, metadata_dict)
        return create_response("success", "评估任务创建成功", {"evaluation_id": evaluation_id})
    except Exception as e:
        return create_response("error", f"创建评估任务失败: {str(e)}")


@router.post("/evaluation/sample")
async def add_evaluation_sample(
        evaluation_id: str = Form(...),
        question: str = Form(...),
        expected_answer: str = Form(...),
        actual_answer: str = Form(...),
        relevance_score: float = Form(0.0),
        accuracy_score: float = Form(0.0)
):
    """
    向指定评估任务添加一个测试样本

    参数：
        evaluation_id (str): 所属评估任务 ID。
        question (str): 测试问题。
        expected_answer (str): 期望的标准答案。
        actual_answer (str): 系统实际生成的答案。
        relevance_score (float): 相关性评分。
        accuracy_score (float): 准确性评分。

    返回：
        JSON 响应，表示是否添加成功。
    """
    try:
        offline_evaluator.add_sample(
            evaluation_id,
            question,
            expected_answer,
            actual_answer,
            relevance_score,
            accuracy_score
        )
        return create_response("success", "评估样本添加成功")
    except Exception as e:
        return create_response("error", f"添加评估样本失败: {str(e)}")


@router.post("/evaluation/complete")
async def complete_evaluation(evaluation_id: str = Form(...), results: str = Form("")):
    """
    完成评估任务

    更新任务状态为 "completed"，并保存汇总结果。

    参数：
        evaluation_id (str): 评估任务 ID。
        results (str): JSON 字符串，包含汇总结果（如平均得分）。
    """
    try:
        results_dict = json.loads(results) if results else {}
        offline_evaluator.complete_evaluation(evaluation_id, results_dict)
        return create_response("success", "评估任务完成")
    except Exception as e:
        return create_response("error", f"完成评估任务失败: {str(e)}")


@router.get("/evaluation/{evaluation_id}")
async def get_evaluation_results(evaluation_id: str):
    """
    获取指定评估任务的完整结果（包含样本列表和指标）

    参数：
        evaluation_id (str): 评估任务 ID。
    """
    try:
        results = offline_evaluator.get_evaluation_results(evaluation_id)
        if results is None:
            raise HTTPException(status_code=404, detail="评估任务未找到")
        return create_response("success", "评估结果获取成功", results)
    except Exception as e:
        return create_response("error", f"获取评估结果失败: {str(e)}")


@router.get("/evaluations/recent")
async def get_recent_evaluations(limit: int = 10):
    """
    获取最近的评估任务列表

    参数：
        limit (int): 返回的最大任务数。
    """
    try:
        evaluations = offline_evaluator.get_recent_evaluations(limit)
        return create_response("success", "评估列表获取成功", evaluations)
    except Exception as e:
        return create_response("error", f"获取评估列表失败: {str(e)}")


@router.post("/evaluation/quality")
async def evaluate_answer_quality(
        question: str = Form(...),
        answer: str = Form(...),
        expected_answer: str = Form(""),
        context: str = Form(""),
        expected_elements: str = Form("")
):
    """
    实时评估单条答案的质量

    调用 AnswerQualityEvaluator 计算相关性、准确性、完整性及综合得分。

    参数：
        question (str): 用户问题。
        answer (str): 待评估的答案。
        expected_answer (str): 标准答案（可选）。
        context (str): JSON 字符串，上下文片段列表。
        expected_elements (str): JSON 字符串，预期关键元素列表。

    返回：
        JSON 响应，data 包含 final_score 和各维度详细指标。
    """
    try:
        context_list = json.loads(context) if context else []
        expected_elements_list = json.loads(expected_elements) if expected_elements else []

        quality = answer_evaluator.evaluate_answer_quality(
            question, answer, expected_answer, context_list, expected_elements_list
        )
        return create_response("success", "答案质量评估成功", quality)
    except Exception as e:
        return create_response("error", f"答案质量评估失败: {str(e)}")


# =================== RAGAS 评估 API ===================

@router.post("/evaluation/ragas/run")
async def run_ragas_evaluation(request: Request):
    """
    触发 RAGAS 评估

    接收评估数据列表，运行 RAGAS 评估并存储结果。

    请求体 JSON 格式：
        {
            "data": [
                {
                    "question": "用户问题",
                    "answer": "系统答案",
                    "contexts": ["上下文1", "上下文2"],
                    "reference": "标准答案（可选）",
                    "reference_contexts": ["标准上下文（可选）"]
                }
            ],
            "metrics": ["faithfulness", "answer_relevancy"]  // 可选，默认4个核心指标
        }
    """
    try:
        body = await request.json()
        data = body.get("data", [])
        metrics = body.get("metrics", None)

        if not data:
            return create_response("error", "评估数据不能为空")

        from backend.evaluation.ragas_evaluator import RagasEvaluator

        evaluator = RagasEvaluator(metrics=metrics)
        result = evaluator.evaluate_dataset(data)

        # 存入 OfflineEvaluator
        evaluation_id = offline_evaluator.create_evaluation(
            evaluation_type="ragas",
            metadata={"metrics": evaluator.metrics}
        )

        for item in data:
            idx = str(data.index(item))
            sample_scores = result.get("per_sample", {}).get(idx, {})

            offline_evaluator.add_ragas_sample(
                evaluation_id=evaluation_id,
                question=item.get("question", ""),
                expected_answer=item.get("reference", ""),
                actual_answer=item.get("answer", ""),
                faithfulness_score=sample_scores.get("faithfulness", 0.0),
                answer_relevancy_score=sample_scores.get("answer_relevancy", 0.0),
                context_precision_score=sample_scores.get("context_precision", 0.0),
                context_recall_score=sample_scores.get("context_recall", 0.0),
                contexts=json.dumps(item.get("contexts", []), ensure_ascii=False),
            )

        for metric_name, value in result.get("scores", {}).items():
            offline_evaluator.add_metric(evaluation_id, f"ragas_{metric_name}", value)

        offline_evaluator.complete_evaluation(evaluation_id, result)

        return create_response("success", "RAGAS 评估完成", {
            "evaluation_id": evaluation_id,
            "scores": result.get("scores", {}),
            "per_sample": result.get("per_sample", {}),
        })
    except Exception as e:
        logger.error(f"RAGAS 评估失败: {e}")
        return create_response("error", f"RAGAS 评估失败: {str(e)}")


@router.get("/evaluation/ragas/results/{evaluation_id}")
async def get_ragas_results(evaluation_id: str):
    """
    获取 RAGAS 评估结果

    从 OfflineEvaluator 中查询 RAGAS 评估任务的结果。
    """
    try:
        results = offline_evaluator.get_evaluation_results(evaluation_id)
        if results is None:
            raise HTTPException(status_code=404, detail="评估任务未找到")
        return create_response("success", "RAGAS 评估结果获取成功", results)
    except HTTPException:
        raise
    except Exception as e:
        return create_response("error", f"获取 RAGAS 评估结果失败: {str(e)}")


# =================== 缓存管理 API ===================

@router.get("/cache/stats")
async def get_cache_statistics():
    """
    获取所有缓存的统计信息

    返回各缓存的当前状态，包括大小、最大容量和过期时间。
    """
    try:
        stats = get_cache_stats()
        return create_response("success", "缓存统计获取成功", stats)
    except Exception as e:
        return create_response("error", f"获取缓存统计失败: {str(e)}")


@router.post("/cache/clear")
async def clear_cache(cache_type: str = Form(default="all")):
    """
    清空指定的缓存

    参数：
        cache_type (str): 缓存类型，可选 "all"、"query"、"vector"、"embedding"、"document"

    返回：
        操作结果
    """
    try:
        cleared = []
        if cache_type == "all":
            clear_all_caches()
            cleared = ["query", "vector", "embedding", "document"]
        elif cache_type == "query":
            query_cache.clear()
            cleared = ["query"]
        elif cache_type == "vector":
            vector_cache.clear()
            cleared = ["vector"]
        elif cache_type == "embedding":
            embedding_cache.clear()
            cleared = ["embedding"]
        elif cache_type == "document":
            document_cache.clear()
            cleared = ["document"]
        else:
            return create_response("error", f"未知的缓存类型: {cache_type}")

        return create_response("success", f"缓存已清空", {"cleared": cleared})
    except Exception as e:
        return create_response("error", f"清空缓存失败: {str(e)}")


@router.post("/cache/document/cleanup")
async def cleanup_document_cache():
    """
    清理过期的文档缓存文件

    返回清理的文件数量。
    """
    try:
        count = document_cache.cleanup_expired()
        return create_response("success", "文档缓存清理完成", {"cleaned_count": count})
    except Exception as e:
        return create_response("error", f"清理文档缓存失败: {str(e)}")