# 待办：增强版 Trace 结构

**状态**：✅ 已完成  
**优先级**：P0（排查不靠猜）  
**前置依赖**：✅ 统一 Agent 输入输出 Schema（已完成）  
**完成日期**：2026-05-04

---

## 一、目标

解决"排查靠猜"问题，实现：
1. 数据流转透明：每个 step 记录 input/output
2. 决策可解释：记录 Agent 为什么做某个决策
3. 质量可评估：顶层 evaluation 快速判断回答质量
4. 成本可监控：tokens_used 记录 LLM 调用成本

---

## 〇、设计约束（重要）

### input 数据来源
- **原则**：input 由编排层（api.py）构建，不修改 Agent 输出接口
- **现状**：已符合，Agent 接收 `*Input` Schema，编排层负责构建

### step 层次关系
- **parent_span_id**：预留字段，暂时为空，用于嵌套子流程

### evaluation 逻辑
- **原则**：不直接写在 api.py，封装成可测试的独立函数
- **位置**：`backend/evaluation/trace_evaluator.py`

### citations 格式
- **现状**：`DocumentChunk.text` 已包含原文，可直接截取 `cited_text`

### tokens_used 嵌入
- **修改**：`SynthesizerOutput` 添加 `tokens_used` 字段
- **回填**：LLM 插件返回 tokens 信息，Agent 填入 output

### FactChecker 快速路径
- **判断标准**：
  1. 单文档（len(chunks) == 1）
  2. 高相似度（consistency_score > 0.9）
  3. 无冲突关键词
- **note 示例**：`"快速路径：单文档且高相似度(>0.9)，直接通过"`

### 持久化与清理
- **策略**：添加 `cleanup_old_traces()` 方法
- **保留期**：
  - traces: 30 天
  - token_usage: 90 天
  - bad_cases: 180 天

---

## 二、目标结构

```json
{
  "trace_id": "xxx",
  "question": "xxx",
  "start_time": "2026-05-03T09:39:35.788532",
  "end_time": "2026-05-03T09:39:39.457458",
  "total_duration_ms": 3669,
  
  "context": {
    "model": "gpt-4o",
    "embedding_model": "text-embedding-3-small",
    "vector_store": "chroma",
    "retrieval_strategy": "hybrid"
  },
  
  "steps": [
    {
      "agent": "TaskRouterAgent",
      "status": "completed",
      "duration_ms": 2,
      "timestamp": "...",
      
      "input": { "question": "..." },
      "output": { "intent": "factual_query", "reasoning": "..." },
      "decision": {
        "reasoning": "问题询问基金管理人，属于事实查询",
        "routing_to": "RetrieverAgent"
      }
    },
    {
      "agent": "RetrieverAgent",
      "status": "completed",
      "duration_ms": 887,
      
      "input": { "query": "...", "top_k": 5 },
      "output": {
        "hybrid_results": {
          "vector_results": [...],
          "bm25_results": [...],
          "merged_results": [...]
        }
      },
      "metadata": { "cache_hit": false }
    },
    {
      "agent": "SynthesizerAgent",
      "status": "completed",
      "duration_ms": 2778,
      
      "output": {
        "answer": "...",
        "citations": [
          { "doc_id": "...", "chunk_id": "chunk_12", "cited_text": "..." }
        ],
        "tokens_used": { "input": 450, "output": 80, "total": 530 }
      }
    },
    {
      "agent": "FactCheckerAgent",
      "status": "completed",
      "duration_ms": 0,
      "note": "快速路径：单文档单事实，直接比对通过，未调用LLM"
    }
  ],
  
  "evaluation": {
    "answer_quality": "high",
    "retrieval_coverage": "complete",
    "hallucination_risk": "low"
  }
}
```

---

## 三、当前状态 vs 目标

| 层级 | 字段 | 当前 | 目标 |
|------|------|------|------|
| 顶层 | `context` | ❌ | ✅ |
| | `evaluation` | ❌ | ✅ |
| steps[] | `input` | ⚠️ Schema有，未记入 | ✅ |
| | `output` | ⚠️ Schema有，未记入 | ✅ |
| | `decision` | ❌ | ✅ |
| | `metadata` | ❌ | ✅ |
| | `note` | ❌ | ✅ |
| RetrieverAgent | `hybrid_results` | ❌ | ✅ |
| SynthesizerAgent | `citations` | ❌ | ✅ |
| | `tokens_used` | ⚠️ 独立表 | ✅ 嵌入step |
| FactCheckerAgent | `note` | ❌ | ✅ |

---

## 四、分批实施计划

### 第一批：核心排查能力（4小时）

**目标**：记录 input/output，排查不靠猜

| 任务 | 文件 | 工时 |
|------|------|------|
| steps 增加 input/output 字段 | `api.py` | 1.5h |
| 各 Agent 返回结果时包含输入快照 | `task_router.py`, `retriever.py`, `judge.py`, `synthesizer.py` | 1h |
| trace API 返回完整步骤数据 | `api.py` | 0.5h |
| 前端展示步骤详情可展开 | `app.py` | 1h |

**改动示例**：

```python
# api.py 修改
step = {
    "agent": "TaskRouterAgent",
    "status": "completed",
    "duration_ms": duration * 1000,
    "timestamp": datetime.utcnow().isoformat(),
    "input": {"question": question},  # 新增
    "output": task_plan.model_dump(),  # 新增（依赖 Schema 统一）
}
```

### 第二批：决策透明化（5.5小时）

**目标**：理解 Agent 为什么做某个决策

| 任务 | 文件 | 工时 |
|------|------|------|
| TaskRouterAgent 记录 decision | `task_router.py` | 1h |
| RelevanceJudgeAgent 记录 threshold_used | `relevance_judge.py` | 1h |
| RetrieverAgent 记录 hybrid_results | `retriever.py` | 1.5h |
| 添加 metadata (cache_hit) | `retriever.py` | 0.5h |
| 前端决策路径可视化 | `app.py` | 1.5h |

**新增字段**：

```python
# RetrieverAgent output 新增
"hybrid_results": {
    "vector_results": [...],  # 向量检索结果
    "bm25_results": [...],    # BM25 检索结果
    "merged_results": [...]   # 合并后结果
}

# RelevanceJudgeAgent output 新增
"decision": {
    "reasoning": "唯一候选文档相似度0.91，包含关键词",
    "threshold_used": 0.7,
    "passed_count": 1,
    "rejected_count": 0
}
```

### 第三批：质量评估 & 成本监控（7小时）

**目标**：整体质量评估和成本监控

| 任务 | 文件 | 工时 |
|------|------|------|
| 顶层 context 全局配置 | `api.py` | 1h |
| SynthesizerAgent 记录 citations | `synthesizer.py` | 1.5h |
| tokens_used 嵌入 step | `synthesizer.py`, `plugins.py` | 1h |
| FactCheckerAgent 记录 note | `fact_checker.py` | 0.5h |
| 顶层 evaluation 质量评估 | `api.py` | 2h |
| 数据库迁移增强 traces 表 | `metrics_collector.py` | 1h |

**新增字段**：

```python
# SynthesizerAgent output 新增
"citations": [
    {
        "doc_id": "xxx",
        "filename": "xxx.pdf",
        "chunk_id": "chunk_12",
        "cited_text": "基金管理人：深圳仟贝..."
    }
],
"tokens_used": {
    "input": 450,
    "output": 80,
    "total": 530
}

# FactCheckerAgent output 新增
"note": "快速路径：单文档单事实，直接比对通过，未调用LLM"

# 顶层新增
"evaluation": {
    "answer_quality": "high",      # high/medium/low
    "retrieval_coverage": "complete",  # complete/partial/empty
    "hallucination_risk": "low"    # low/medium/high
}
```

---

## 五、文件修改清单

| 文件 | 第一批 | 第二批 | 第三批 |
|------|--------|--------|--------|
| `backend/api.py` | ✅ | ✅ | ✅ |
| `backend/agents/task_router.py` | ✅ | ✅ | |
| `backend/agents/retriever.py` | ✅ | ✅ | |
| `backend/agents/relevance_judge.py` | ✅ | ✅ | |
| `backend/agents/synthesizer.py` | ✅ | | ✅ |
| `backend/agents/fact_checker.py` | ✅ | | ✅ |
| `backend/observability/metrics_collector.py` | | | ✅ |
| `backend/models/schemas.py` | | ✅ | ✅ |
| `frontend/app.py` | ✅ | ✅ | ✅ |

---

## 六、验证方案

### 第一批验证

```bash
# 查询并获取 trace
curl -X POST http://localhost:8000/api/v1/query -d "question=test"
# 复制 trace_id

# 查看 trace 详情
curl http://localhost:8000/api/v1/trace/{trace_id}

# 验证：每个 step 都有 input/output 字段
```

### 第二批验证

```bash
# 检查 RetrieverAgent 的 hybrid_results
curl http://localhost:8000/api/v1/trace/{trace_id}
# 验证：output.hybrid_results.vector_results 存在

# 检查 RelevanceJudgeAgent 的 decision
# 验证：output.decision.threshold_used 存在
```

### 第三批验证

```bash
# 检查顶层 context 和 evaluation
curl http://localhost:8000/api/v1/trace/{trace_id}
# 验证：context.model, evaluation.answer_quality 存在

# 检查 SynthesizerAgent 的 citations 和 tokens_used
# 验证：output.citations, output.tokens_used 存在
```

---

## 七、风险点

| 风险 | 应对 |
|------|------|
| 数据库表结构变更 | SQLite ALTER TABLE 或重建 |
| trace 数据量增大 | 压缩存储或定期清理 |
| 前端展示性能 | 分页或懒加载 |

---

## 八、ROI 分析

| 批次 | 核心价值 | 工时 | ROI |
|------|----------|------|-----|
| 第一批 | 排查不靠猜 | 4h | ⭐⭐⭐⭐⭐ |
| 第二批 | 决策透明化 | 5.5h | ⭐⭐⭐⭐ |
| 第三批 | 质量监控 | 7h | ⭐⭐⭐ |

**典型案例**：UUID 覆盖文件名 bug，如有 input/output 记录，一眼就能在 RetrieverAgent 的 output 里看到 `filename` 字段异常。

---

## 九、问题修复记录（2026-05-04）

### P0：hallucination_risk 误判 ✅ 已修复

**问题描述**：Jaccard 相似度只能做字面匹配，无法理解语义等价性。答案正确但字面相似度低时，`hallucination_risk` 被错误标为 `high`。

**修复方案**：
- 不直接映射 `consistency_score` 到 `hallucination_risk`
- 增加语义判断：答案长度、引用数量、来源多样性
- 明确文档：Jaccard 低不等于幻觉，只是字面相似度低
- 快速路径标记降低风险

**修改文件**：`backend/evaluation/trace_evaluator.py`

---

### P1：steps[].input 记录标准不统一 ✅ 已修复

**问题描述**：后续 Agent 的 input 被简化，排查时需要回溯上一步 output。

**修复方案**：
- 添加 `_truncate_chunks_for_trace()` 辅助函数
- 所有步骤的 input 包含 chunks 摘要（source + page + text[:100]）
- 最多记录 3 个 chunks，超出时显示提示

**修改文件**：`backend/api.py`

---

### P2：citation_count 区分 ✅ 已修复

**问题描述**：`reference_count` 是输入候选数，不是实际引用数，无法评估检索利用率。

**修复方案**：
- `SynthesizerOutput` 新增 `citation_count` 字段
- 计算方式：`cited_text` 出现在答案中的 chunks 数量

**修改文件**：`backend/models/schemas.py`, `backend/agents/synthesizer.py`

---

### P3：duration_ms 显示 ✅ 已修复

**问题描述**：`duration_ms: 0` 造成误解，用户可能以为没执行。

**修复方案**：
- 添加 `_format_duration_ms()` 辅助函数
- 设置下限为 1ms，避免 0 值的歧义

**修改文件**：`backend/api.py`

---

### P4：parent_span_id 预留 ✅ 已预留

**状态**：字段已预留，暂时为空，全流程顺序执行无需修改。

---

*文档更新日期：2026-05-04*
