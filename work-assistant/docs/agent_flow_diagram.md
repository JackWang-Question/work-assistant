# Agent 流程图

**生成时间**：2026-05-17  
**版本**：v3.0  
**状态**：当前实现

---

## 一、系统概览

办公智能助手是一个基于多 Agent 协作的文档问答系统，包含两条主要流程：

1. **文档入库流程**：上传 → 解析 → 文档识别 → 分块向量化 → 存储
2. **查询回答流程**：路由（复杂度评分 + LLM 意图解析 + 验证）→ 检索（含多跳/自省）→ 过滤 → 生成 → 核查（含 Reflection + 维度分析）

---

## 二、Agent 清单

| Agent | 职责 | LLM | Embedding | 触发条件 |
|-------|------|-----|-----------|----------|
| DocumentParserAgent | 解析文档提取文本 | ❌ | ❌ | 文档上传 |
| DocumentRecognizer | 从问题中识别文档名称 | ❌ | ❌ | 每次检索前自动触发 |
| KnowledgeBuilderAgent | 文档分块向量化 | ❌ | ✅ Qwen | 文档上传 |
| ComplexityScorer | 查询复杂度评分 | ❌ | ❌ | 每次路由（前置步骤） |
| TaskRouterAgent | 意图识别路径规划 | ✅ DeepSeek | ❌ | 复杂度 ≥ 0.35 |
| RouterValidator | LLM 输出验证与修复 | ❌ | ❌ | LLM 路由输出后 |
| QueryRewriterAgent | 查询改写优化 | ✅ DeepSeek | ❌ | 口语化查询 / 检索自省兜底 |
| RetrieverAgent | 混合检索（单跳） | ❌ | ✅ Qwen | 每次查询 |
| ReActRetriever | 多跳链式检索 | ✅ DeepSeek | ✅ Qwen | intent=multi_hop |
| RelevanceJudgeAgent | 相关性判断过滤 | ✅ DeepSeek | ❌ | 候选数 ≥ 5 时 LLM 重排 |
| SynthesizerAgent | 答案合成 | ✅ DeepSeek | ❌ | 每次查询 |
| FactCheckerAgent | 事实一致性核查 + 维度分析 | ✅ DeepSeek | ❌ | 每次查询 |
| TraceEvaluator | 质量评估 | ❌ | ❌ | 每次查询完成 |

注：
- DocumentRecognizer 是全局单例，供 RetrieverAgent 调用，不是独立 Agent
- ReActRetriever 不是独立 Agent，内部委托 RetrieverAgent 执行检索，对外接口一致（RetrieverInput→RetrieverOutput）
- ComplexityScorer、RouterValidator 是 TaskRouterAgent 的内部组件
- FactCheckerAgent 同时负责 LLM 维度分析（analyze_dimensions），为 Reflection 补充检索提供精准关键词

---

## 三、文档入库流程

```
┌─────────────────────────────────────────────────────────────────┐
│                        文档入库流程                               │
└─────────────────────────────────────────────────────────────────┘

    ┌──────────┐
    │ 用户上传  │
    │  文档    │
    └────┬─────┘
         │
         ▼
    ┌──────────────────────┐
    │   FileHandler        │
    │   保存文件到本地      │
    └──────────┬───────────┘
               │
               ▼
    ┌──────────────────────┐
    │  DocumentParserAgent │
    │  解析文档提取文本      │
    │  支持 PDF/Word/TXT   │
    └──────────┬───────────┘
               │
               ▼
    ┌──────────────────────┐
    │ KnowledgeBuilderAgent│
    │  文档分块            │──────┐
    │  向量化 (Qwen)        │      │ Embedding API
    │  建立索引            │◄─────┘
    └──────────┬───────────┘
               │
               ▼
    ┌──────────────────────┐
    │     VectorStore      │
    │   Chroma 向量库      │
    │   BM25 索引          │
    └──────────────────────┘
```

---

## 四、查询回答流程（主流程）

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                              查询回答流程（主流程）                                                 │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘

          ┌──────────┐
          │ 用户提问  │
          └────┬─────┘
               │
               ▼
    ┌──────────────────────────────────────────────┐
    │             TaskRouterAgent                  │
    │                                             │
    │  ┌─────────────────────────────────┐        │
    │  │ 1. ComplexityScorer 评分        │        │
    │  │    0-1分，阈值 0.35             │        │
    │  │    模式：复合意图/属性传递/      │        │
    │  │    时间对比/多问句/简单减分      │        │
    │  └──────────────┬──────────────────┘        │
    │                 │                            │
    │          score ≥ 0.35 ?                      │
    │           ┌────┴────┐                       │
    │           │是       │否                      │
    │           ▼         ▼                        │
    │    LLM 路由解析   规则关键词匹配              │
    │    (DeepSeek)    (intent_registry)           │
    │           │         │                        │
    │           ▼         │                        │
    │    RouterValidator  │                        │
    │    JSON验证+修复    │                        │
    │    依赖/循环检查    │                        │
    │    参数规范化       │                        │
    │           │         │                        │
    │           └────┬────┘                       │
    │                │                             │
    │     RouterOutput {intent, subtasks,          │
    │       execution_order, final_step}           │
    └──────────────┬───────────────────────────────┘
                   │
                   │  intent ──────────────────────────┐
                   │                                    │
                   ├─ general/retrieval/...             │  intent=multi_hop
                   │                                    │
                   ▼                                    ▼
    ┌─────────────────────────┐       ┌─────────────────────────────────────┐
    │     RetrieverAgent      │       │        ReActRetriever              │
    │     单跳混合检索          │       │  Think→Act→Observe 循环             │
    │     Vector+BM25         │       │  LLM: DeepSeek (Think)             │
    │     Embedding:Qwen      │       │  内部委托 RetrieverAgent            │
    │     DocumentRecognizer  │       └──────────────┬──────────────────────┘
    │     自动文档名识别过滤      │                      │
    │     QueryRewriter(可选)  │                      │
    └────────────┬────────────┘                      │
                 │                                    │
                 │            ┌───────────────────────┘
                 │            │
                 ▼            ▼
         统一输出 RetrieverOutput
         {candidates, matched_documents, total_count,
          match_details: {hop_details, total_hops, degraded}}
                 │
                 ▼
    ┌──────────────────────────┐
    │   RelevanceJudgeAgent    │
    │   相关性判断             │──────────────┐
    │   规则打分 / LLM重排     │              │ candidates ≥ 5 且 LLM 可用
    │   过滤低质量切片         │              │
    └──────────────┬───────────┘◄─────────────┘
                   │
                   │ JudgeOutput {relevant_chunks, filtered_count, scoring_details}
                   │
                   ▼
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 步骤 3.5：检索结果自省                                                                             │
│                                                                                                   │
│       ┌─────────────────────────┐                                                                │
│       │    relevant_chunks      │                                                                │
│       │        == 0 ?           │                                                                │
│       └──┬──────────────────┬───┘                                                                │
│          │否                │是（强触发）                                                          │
│          │                  ▼                                                                    │
│          │   ┌──────────────────────────────────┐                                                │
│          │   │ 第一级：策略切换 hybrid→bm25     │                                                │
│          │   │ need_rerank=False                │                                                │
│          │   └───────────────┬──────────────────┘                                                │
│          │                   │                                                                    │
│          │             有结果？──否──→ ┌─────────────────────────────────┐                       │
│          │              │             │ 第二级：QueryRewriter 改写兜底  │                       │
│          │              │             │ need_rerank=False               │                       │
│          │              │             └───────────────┬─────────────────┘                       │
│          │              │                             │                                         │
│          │              │                             ▼                                         │
│          │              │                合并去重→relevance_score 重排→Top-8                    │
│          │              │                             │                                         │
│          │              └─────────────────────────────┘                                         │
│          │                                    │                                                  │
│          │  仍无结果→relevant_chunks=[] Synthesizer兜底"无法回答"                                │
│          ▼                                    ▼                                                  │
│       relevant_chunks（可能已补充）                                                                │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│ 步骤 4-5：Reflection 循环（最多 2 轮）                                                             │
│                                                                                                   │
│       ┌──────────────────────────────────┐  round 0                                               │
│       │ SynthesizerAgent                 │── 答案合成                                              │
│       │ LLM: DeepSeek                    │                                                         │
│       └──────────────────┬───────────────┘                                                         │
│                          │                                                                        │
│                          ▼                                                                        │
│       ┌──────────────────────────────────┐                                                        │
│       │ FactCheckerAgent                 │── 事实核查                                              │
│       │ Jaccard 相似度 + 快速路径判断     │                                                        │
│       │ + LLM 维度分析(analyze_dimensions)│                                                        │
│       └──────────────────┬───────────────┘                                                         │
│                          │                                                                        │
│                          │ consistency_score > 0.5 ?                                               │
│                          ▼                                                                        │
│               ┌───────────────────────┐                                                           │
│               │  首轮快速通过?         │                                                           │
│               └───────────┬───────────┘                                                           │
│                      │是                │否                                                        │
│                      ▼                  │                                                          │
│                   直接输出         ┌─────┴──────────────┐                                          │
│                                   │ LLM 维度分析        │                                          │
│                                   │ dimension_coverage  │                                          │
│                                   │ supplement_keywords │                                          │
│                                   │ target_documents    │                                          │
│                                   └─────┬──────────────┘                                          │
│                                         │                                                        │
│                                         ▼                                                        │
│                                   补充检索（精准关键词+目标文档过滤）                                │
│                                   → Judge 过滤 → 合并去重                                         │
│                                         │                                                        │
│                                         ▼                                                        │
│                                   round 1: Synthesizer（带反思上下文+维度信息）                    │
│                                         │                                                        │
│                                         ▼                                                        │
│                                   FactChecker + 维度分析                                          │
│                                         │                                                        │
│                                         ▼                                                        │
│                               ┌──────────────────────────┐                                       │
│                               │  coverage 判断            │                                       │
│                               │  ≥0.8 通过                │                                       │
│                               │  提升>0.1 通过             │                                       │
│                               │  下降 → 回退首轮结果        │                                       │
│                               │  停滞 → 回退首轮结果        │                                       │
│                               └──────────┬───────────────┘                                       │
│                                          │                                                      │
│                                          ▼                                                      │
│                                   最终答案                                                        │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
                   │
                   ▼
    ┌──────────────────────────┐
    │     TraceEvaluator       │
    │     质量评估              │
    │     answer_quality       │
    │     retrieval_coverage   │
    │     hallucination_risk   │
    └──────────────┬───────────┘
                   │
                   ▼
          ┌──────────┐
          │ 返回答案  │
          │ + 来源   │
          │ + 评估   │
          └──────────┘
```

---

## 五、ReAct 多跳检索详解

当 TaskRouter 识别 `intent=multi_hop` 时，api.py 选择 ReActRetriever 替代 RetrieverAgent：

```
    原始问题："聚鸣匠传12号的管理人是谁？他管的另一只基金风险等级？"
                            │
                            ▼
                    ┌───────────────┐
                    │  Hop 0: Think │
                    │  分解问题生成   │
                    │  第一个子查询   │
                    │  LLM: DeepSeek│
                    └───────┬───────┘
                            │ next_query: "聚鸣匠传12号 基金管理人"
                            ▼
                    ┌───────────────┐
                    │  Hop 0: Act   │
                    │  RetrieverAgent│
                    │  单次混合检索   │
                    └───────┬───────┘
                            │ candidates
                            ▼
                    ┌───────────────┐
                    │ Hop 0: Observe│
                    │  提取 top-3   │
                    │  snippets     │
                    │  提取实体     │
                    └───────┬───────┘
                            │ 退出判断：客观信号驱动
                            │ （无新增chunks/无新实体 → 退出）
                            ▼
                    ┌───────────────┐
                    │  Hop 1: Think │
                    │  分析已有结果  │
                    │  生成下一步查询 │
                    │  LLM: DeepSeek│
                    └───────┬───────┘
                            │ next_query: "XX基金管理人 另一只基金 风险等级"
                            ▼
                    ┌───────────────┐
                    │  Hop 1: Act   │
                    │  RetrieverAgent│
                    └───────┬───────┘
                            │
                            ▼
                    ┌───────────────┐
                    │ Hop 1: Observe│
                    └───────┬───────┘
                            │
                            ▼
                    合并去重 → RetrieverOutput
                    match_details: {
                      hop_details: [...],
                      total_hops: 2,
                      degraded: false
                    }
```

### 退化机制

Think 输出校验失败（JSON 畸形、缺必要字段且无法修复）时，退化到单次检索：
- 首跳失败：直接走 RetrieverAgent 单次检索
- 非首跳失败：使用已收集的 candidates
- 退化信号：`match_details["degraded"] = True`

### Observations 噪声修剪

每跳的 observations 做三层修剪，防止 Prompt 膨胀：
1. 每个 snippet 截断前 200 字
2. 正则过滤模板化段落（风险揭示、免责声明等）
3. 总量超 1500 字时只保留最近 2 跳，更早的只留 extracted_entities

---

## 六、检索结果自省详解

```
    Judge 输出 relevant_chunks
            │
            ▼
    ┌───────────────────┐
    │ relevant_chunks   │
    │     == 0 ?        │
    └──┬─────────────┬──┘
       │否           │是（强触发）
       │             ▼
       │    ┌──────────────────────────────────┐
       │    │ 第一级：策略切换 hybrid→bm25     │
       │    │ need_rerank=False                │
       │    └───────────────┬──────────────────┘
       │                   │
       │             有结果？──否──→ ┌─────────────────────────────────┐
       │              │             │ 第二级：QueryRewriter 改写兜底  │
       │              │             │ need_rerank=False               │
       │              │             └───────────────┬─────────────────┘
       │              │                             │
       │              │                             ▼
       │              │                合并去重→relevance_score 重排→Top-8
       │              │                             │
       │              └─────────────────────────────┘
       │                                    │
       │  仍无结果→relevant_chunks=[] Synthesizer兜底"无法回答"
       ▼                                    ▼
    relevant_chunks（可能已补充）
```

---

## 七、意图类型

| 意图 | 描述 | 检索策略 | max_hops | 关键词 | 优先级 |
|------|------|----------|----------|--------|--------|
| retrieval | 信息检索 | hybrid | 1 | 查询、搜索、找、查看 | 0 |
| summarization | 文档总结 | semantic | 1 | 总结、概括、摘要、归纳、提炼 | 10 |
| comparison | 对比分析 | hybrid | 1（max_results=10） | 比较、对比、区别、差异 | 10 |
| calculation | 数据计算 | bm25 | 1（max_results=3） | 计算、统计、数字、多少 | 10 |
| multi_hop | 多跳链式检索 | hybrid | 2 | 先、再、之后、他的、相同、同类 | 20 |
| multi_dimension | 同实体多维度 | hybrid | 1（max_results=15） | 分别、各是什么、都是什么 | 15 |
| general_question | 普通问答（兜底） | hybrid | 1 | （无关键词） | 0 |

---

## 八、Reflection 循环详解

Reflection 循环的核心改进是从 Jaccard 一致性评分切换到 **LLM 维度分析**驱动的 coverage 判断：

```
    FactChecker 输出 consistency_score ≤ 0.5
                │
                ▼
    ┌───────────────────────────────┐
    │ FactChecker.analyze_dimensions│
    │ LLM: DeepSeek                 │
    │                               │
    │ 输出：                         │
    │ - dimensions: [{name,covered}]│
    │ - dimension_coverage: 0~1     │
    │ - supplement_keywords: [...]  │
    │ - target_documents: [...]     │
    └───────────────┬───────────────┘
                    │
                    ▼
    ┌───────────────────────────────────────────┐
    │ 补充检索                                   │
    │ query = 原问题 + supplement_keywords       │
    │ where_filter = target_documents 映射       │
    │ (DocumentRecognizer 模糊匹配)              │
    │ skip_document_filter=True                  │
    │ enable_rewrite=False                       │
    └───────────────┬───────────────────────────┘
                    │
                    ▼
    补充结果 → Judge 过滤 → 合并去重
                    │
                    ▼
    Synthesizer（带 reflection_context）
    包含：suggestions + missing_aspects + dimensions + coverage
                    │
                    ▼
    FactChecker + 维度分析
                    │
                    ▼
    ┌───────────────────────────┐
    │ coverage 退出判断          │
    │                           │
    │ ≥ 0.8          → 通过     │
    │ 提升 > 0.1     → 通过     │
    │ 下降           → 回退首轮 │
    │ 停滞（≤0提升） → 回退首轮 │
    └───────────────────────────┘
```

### 维度分析降级

LLM 维度分析失败时，降级为规则方法：
- `dimension_coverage` = `consistency_score`（Jaccard 分数）
- `supplement_keywords` = `missing_aspects`（正则提取的关键短语）
- `target_documents` = []（退化为全文档搜索）

---

## 九、ComplexityScorer 评分机制

```
    用户问题
        │
        ▼
    ┌───────────────────────────────────┐
    │ 1. 复合意图模式（最高0.40）        │
    │    先...再、然后...对比、同时...   │
    │                                   │
    │ 2. 属性传递模式（最高0.45）        │
    │    与...相同、同...的、同类...     │
    │    （多跳强信号）                  │
    │                                   │
    │ 3. 时间对比模式（最高0.20）        │
    │    去年/今年、变化/趋势           │
    │                                   │
    │ 4. 多问句模式（最高0.40）         │
    │    多个问号、是否...是否          │
    │                                   │
    │ 5. 简单模式减分（最低-0.30）      │
    │    短单句、是什么/有哪些/是谁     │
    │                                   │
    │ 6. 长度因子                       │
    │    >100字: +0.15                  │
    │    >50字: +0.08                   │
    │    <15字: -0.10                   │
    └──────────────┬────────────────────┘
                   │
                   ▼
            归一化到 [0, 1]
                   │
                   ▼
         ┌─────────────────┐
         │ score ≥ 0.35 ?  │
         │   → 使用 LLM    │
         │   → 否则规则    │
         └─────────────────┘
```

---

## 十、RouterValidator 验证流程

```
    LLM 原始响应
        │
        ▼
    ┌──────────────────┐
    │ 清理响应          │
    │ 移除 Markdown块  │
    │ 移除前缀文字     │
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────┐
    │ JSON 解析         │
    │ 失败 → 返回错误   │
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────┐
    │ 必要字段检查      │
    │ intent/subtasks/ │
    │ execution_order  │
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────┐
    │ subtasks 验证     │
    │ id/intent/desc   │
    │ search_terms默认  │
    │ depends_on默认    │
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────┐
    │ execution_order   │
    │ 类型检查          │
    │ 缺失任务自动追加  │
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────┐
    │ 依赖关系验证      │
    │ 拓扑排序检测      │
    │ 循环依赖检测      │
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────┐
    │ final_step 修复   │
    │ 缺失时自动设置    │
    └────────┬─────────┘
             │
             ▼
    ┌──────────────────┐
    │ 参数规范化        │
    │ 从 intent_registry│
    │ 合并默认参数      │
    └──────────────────┘
```

### 常见错误修复

`repair_common_errors` 方法尝试自动修复：
- 尾部缺少 `}`
- 多余的逗号（`,}` → `}`）
- 修复后重新验证

---

## 十一、Trace 结构示例

### 单跳查询

```json
{
  "trace_id": "abc123",
  "question": "R5级产品的风险等级是多少？",
  "steps": [
    {"agent": "TaskRouterAgent", "phase": "routing", "round": 0},
    {"agent": "RetrieverAgent", "phase": "retrieval", "round": 0},
    {"agent": "RelevanceJudgeAgent", "phase": "retrieval", "round": 0},
    {"agent": "SynthesizerAgent", "phase": "generation", "round": 0},
    {"agent": "FactCheckerAgent", "phase": "generation", "round": 0}
  ],
  "evaluation": {
    "answer_quality": "high",
    "retrieval_coverage": "complete",
    "hallucination_risk": "low"
  }
}
```

### 多跳查询（含自省 + Reflection）

```json
{
  "trace_id": "def456",
  "question": "聚鸣匠传12号的管理人是谁？他管理的另一只基金风险等级？",
  "steps": [
    {"agent": "TaskRouterAgent", "phase": "routing", "round": 0,
     "output": {"intent": "multi_hop", "llm_used": true, "score": 0.75}},
    {"agent": "RetrieverAgent", "phase": "retrieval", "round": 0,
     "output": {"total_count": 8, "match_details": {"total_hops": 2, "degraded": false}}},
    {"agent": "RelevanceJudgeAgent", "phase": "retrieval", "round": 0,
     "output": {"filtered_count": 3, "relevant_chunks_count": 5}},
    {"agent": "RetrievalIntrospection", "phase": "retrieval", "round": 0,
     "output": {"trigger": "strong", "method": "strategy_switch", "new_chunks": 2}},
    {"agent": "SynthesizerAgent", "phase": "generation", "round": 0},
    {"agent": "FactCheckerAgent", "phase": "generation", "round": 0,
     "output": {"consistency_score": 0.35}},
    {"agent": "FactCheckerAgent", "phase": "dimension_analysis", "round": 0,
     "output": {"dimension_coverage": 0.4, "supplement_keywords": ["XX基金", "风险等级"]}},
    {"agent": "RetrieverAgent", "phase": "generation", "round": 1,
     "data_flow": {"trigger": "reflection_low_score", "supplement_keywords": ["XX基金", "风险等级"]}},
    {"agent": "RelevanceJudgeAgent", "phase": "generation", "round": 1},
    {"agent": "SynthesizerAgent", "phase": "generation", "round": 1},
    {"agent": "FactCheckerAgent", "phase": "generation", "round": 1,
     "output": {"consistency_score": 0.72, "dimension_coverage": 0.85}}
  ],
  "evaluation": {
    "answer_quality": "high",
    "retrieval_coverage": "complete",
    "hallucination_risk": "low"
  }
}
```

---

## 十二、降级策略

| 组件 | 正常流程 | 降级条件 | 降级方案 |
|------|----------|----------|----------|
| TaskRouterAgent | LLM 意图解析 | 复杂度 < 0.35 或 LLM 不可用 | 规则关键词匹配 |
| RouterValidator | 验证 LLM 输出 | JSON 解析失败 | repair_common_errors 修复后重试 |
| QueryRewriterAgent | LLM 查询改写 | LLM 不可用或短查询 | 返回空列表（不触发改写） |
| RetrieverAgent | 向量+BM25 混合检索 | Embedding 不可用 | 占位向量 [0.1]*384 |
| RelevanceJudgeAgent | LLM 重排打分 | 候选数 < 5 或 LLM 不可用 | 规则关键词打分 |
| SynthesizerAgent | LLM 答案生成 | LLM 不可用 | 模板答案兜底 |
| FactCheckerAgent | Jaccard + 维度分析 | 单文档 + 相似度 > 0.9 | 快速路径跳过 |
| FactChecker 维度分析 | LLM 分析维度覆盖 | LLM 不可用 | 降级到 missing_aspects 规则提取 |
| ReActRetriever | Think→Act→Observe | Think LLM 输出畸形 | 退化到单次检索 |
| 检索自省 | 策略切换+改写兜底 | 所有手段仍无结果 | relevant_chunks=[]，Synthesizer 兜底 |
| 维度分析→补充检索 | 精准关键词+目标文档过滤 | target_documents 映射失败 | 退化为全文档搜索 |

---

## 十三、数据流向图

```
                    ┌─────────────────────────────────────────┐
                    │              外部依赖                    │
                    └─────────────────────────────────────────┘
                                    │
          ┌─────────────────────────┼─────────────────────────┐
          │                         │                         │
          ▼                         ▼                         ▼
   ┌────────────┐          ┌────────────┐          ┌────────────┐
   │ DeepSeek   │          │   Qwen     │          │  Chroma    │
   │  LLM API   │          │ Embedding  │          │ VectorStore│
   └─────┬──────┘          └─────┬──────┘          └─────┬──────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────────────────────────────────────────────────────┐
│                        Agent 编排层                              │
│                                                                  │
│  TaskRouter ─→ QueryRewriter ─→ Retriever ─→ RelevanceJudge    │
│    │    │         ↑               ↑    ↑          │              │
│    │    │         │         ┌─────┴──────┤         │              │
│    │  Complexity  │         │ReActRetriever│       │              │
│    │  Scorer      │         │ (Think+委托) │       │              │
│    │    │         │         └────────────┘        │              │
│    │  Router      │                               │              │
│    │  Validator   │                    ┌──────────┘              │
│    │    │         │                    ▼                         │
│    │    │         │           检索结果自省                        │
│    │    │         │         (策略切换/改写兜底)                   │
│    │    │         │                    │                         │
│    └────┼─────────┼────────────────────┼─────────────────────────┘
│         │         │                    │                         │
│         │         │       Synthesizer ←→ FactChecker             │
│         │         │        (Reflection + 维度分析)                │
│         │         │                    │                         │
└─────────┼─────────┼────────────────────┼─────────────────────────┘
          │         │                    │
          │         │                    ▼
          │         │          ┌────────────────┐
          │         │          │  TraceEvaluator │
          │         │          │    评估层       │
          │         │          └────────────────┘
          │         │
          ▼         ▼
   DocumentRecognizer  (全局单例，RetrieverAgent 调用)
   (文档名识别+过滤条件生成)
```

---

## 十四、配置说明

### 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | 必填 |
| `DEEPSEEK_API_BASE` | DeepSeek API 地址 | `https://api.deepseek.com/v1` |
| `SILICONFLOW_API_KEY` | SiliconFlow API 密钥（Qwen） | 必填 |
| `SILICONFLOW_API_BASE` | SiliconFlow API 地址 | - |
| `LLM_MODEL` | LLM 模型名称 | `deepseek-chat` |
| `EMBEDDING_MODEL` | 嵌入模型名称 | `Qwen/Qwen3-Embedding-4B` |
| `RERANKER_MODEL` | 重排序模型名称 | `Qwen/Qwen3-Reranker-4B` |
| `ROUTER_USE_LLM` | 路由是否使用 LLM | `true` |
| `ROUTER_USE_CACHE` | 路由是否使用缓存 | `true` |
| `ROUTER_LLM_TIMEOUT` | 路由 LLM 超时时间（秒） | `3.0` |
| `ROUTER_LLM_RETRIES` | 路由 LLM 重试次数 | `1` |
| `REFLECTION_THRESHOLD_FIRST` | 首轮 Reflection 退出阈值 | `0.5` |
| `COVERAGE_THRESHOLD` | 维度覆盖率通过阈值 | `0.8` |
| `COVERAGE_IMPROVEMENT_MIN` | 维度覆盖率最小提升量 | `0.1` |
| `RETRIEVAL_SELF_REFLECTION_WEAK` | 启用检索自省弱触发 | `false` |

### 触发阈值

| 参数 | 阈值 | 说明 |
|------|------|------|
| ComplexityScorer | 复杂度 ≥ 0.35 | 触发 LLM 意图解析 |
| QueryRewriterAgent | 口语化查询 / 短查询(<4字) | 触发查询改写 |
| RelevanceJudgeAgent | 候选数 ≥ 5 且 LLM 可用 | 触发 LLM 重排 |
| FactCheckerAgent | 单文档 + 相似度 > 0.9 | 触发快速路径跳过 |
| 检索自省（强触发） | `relevant_chunks == 0` | Judge 无相关结果 |
| 检索自省（弱触发） | 平均分 < 0.4 | 默认关闭 |
| Reflection 循环 | `consistency_score ≤ 0.5` | 首轮未通过 |
| 维度分析 | `consistency_score ≤ 0.5` | Jaccard 低分触发 LLM 维度分析 |

---

## 十五、性能指标

| Agent | 平均耗时 | 主要耗时来源 |
|-------|----------|--------------|
| ComplexityScorer | <1ms | 纯正则匹配 |
| TaskRouterAgent | 50-200ms | LLM 调用（如触发） |
| RouterValidator | <5ms | JSON 解析 + 依赖检查 |
| DocumentRecognizer | <5ms | 字符串匹配 |
| RetrieverAgent | 200-800ms | Embedding API + 向量检索 |
| ReActRetriever (2跳) | 1-3s | 2×检索 + 2×Think LLM |
| RelevanceJudgeAgent | 10-100ms | LLM 重排（如触发） |
| SynthesizerAgent | 1-3s | LLM 答案生成 |
| FactCheckerAgent | 1-10ms | Jaccard 计算 |
| FactChecker 维度分析 | 200-500ms | LLM 调用（如触发） |

**典型单跳查询总耗时**：2-4 秒  
**典型多跳查询总耗时**：4-8 秒  
**含 Reflection 循环总耗时**：5-12 秒

---

*文档更新时间：2026-05-17*
