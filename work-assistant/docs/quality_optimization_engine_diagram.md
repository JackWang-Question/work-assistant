# 质量保障与优化引擎 流程图

**生成时间**：2026-05-17  
**版本**：v1.0  
**状态**：当前实现

---

## 一、系统概览

质量保障与优化引擎是一个离线质量诊断与优化建议模块，基于 LangGraph StateGraph 编排。通过分析 trace 数据自动识别质量问题，诊断根因，生成优化建议（含可执行脚本），辅助人工改善系统表现。

核心流程：**巡检 → 诊断 → 编排 → 执行 Worker(s) → 生成报告**

---

## 二、组件清单

| 组件 | 职责 | LLM | 数据源 | 触发方式 |
|------|------|-----|--------|----------|
| OptimizationEngine | LangGraph 编排入口 | ❌ | ❌ | API / CLI / 前端 |
| patrol_node | 巡检筛选 bad case | ❌ | metrics.db | 每次诊断 |
| diagnose_node | 根因分析 | ✅ DeepSeek | metrics.db | 有 bad case 时 |
| orchestrate_node | 查决策表触发 Worker | ❌ | ❌ | 有根因时 |
| workers_node | 执行优化 Worker | ❌ | ❌ | 编排决策后 |
| report_node | 生成报告+Markdown | ❌ | metrics.db | 每次诊断 |
| RetrievalTuner | 检索参数与策略优化 | ❌ | ❌ | retrieval_recall/precision_low |
| PromptAdjuster | Prompt 模板优化 | ❌ | ❌ | precision_low / hallucination |
| KBEnricher | 知识库内容补充建议 | ❌ | ❌ | recall_low / hallucination |
| EmbeddingRebuilder | Embedding 重建建议（预留） | ❌ | ❌ | recall/precision_low（检索极低时） |
| IntentRuleUpdater | 意图规则优化建议（预留/二期） | ❌ | ❌ | intent_misclassify（未实现） |
| OptimizationDB | 数据库读写 | ❌ | metrics.db | 贯穿全流程 |
| report.py | Markdown 报告生成 | ❌ | ❌ | report_node 调用 |

---

## 三、整体流程图

```
┌─────────────────────────────────────────────────────────────────┐
│                    手动触发（API / CLI / 前端）                   │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                     LangGraph StateGraph                                 │
│                                                                          │
│  patrol ──→ diagnose ──→ orchestrate ──→ workers ──→ report             │
│                                                                          │
│  State: {                                                                │
│    mode: "batch" | "single",                                             │
│    input_params: {time_range | trace_id | limit},                        │
│    traces: [...],                                                        │
│    bad_cases: [...],            ← BadCase: {trace_id, reason, is_manual} │
│    root_causes: [...],          ← RootCause: {trace_id, root_cause,      │
│    worker_plan: {...},                      evidence, llm_analysis}       │
│    worker_outputs: [...],       ← WorkerOutput: {worker_name,             │
│    report: {...},                           root_cause, suggestion_type,  │
│    report_id: str,                          content}                      │
│    markdown_path: str                                                    │
│  }                                                                       │
└──────────────────────────────────────────────────────────────────────────┘
                           │
                           ▼
               ┌────────────────────┐
               │  metrics.db 持久化  │
               │  + Markdown 文件    │
               └────────────────────┘
```

---

## 四、patrol 节点详解（巡检）

```
                  ┌──────────────┐
                  │   输入模式    │
                  └──────┬───────┘
                         │
                ┌────────┴────────┐
                │                 │
          mode=batch        mode=single
                │                 │
                ▼                 ▼
    ┌───────────────────┐  ┌──────────────────┐
    │ 查询时间范围内     │  │ 查询指定 trace   │
    │ 所有 trace        │  │ 及其 steps       │
    │ (OptimizationDB)  │  │                  │
    └────────┬──────────┘  └────────┬─────────┘
             │                      │
             ▼                      ▼
    ┌───────────────────┐  ┌──────────────────┐
    │ 逐步骤提取指标     │  │ 直接标记为        │
    │ 重建 evaluation   │  │ "人工指定"        │
    │                   │  │ is_manual=True    │
    │ 从三个 Agent 提取: │  │ 跳过阈值判定      │
    │ - FactChecker     │  └────────┬─────────┘
    │   consistency_score│          │
    │   hallucination    │          │
    │ - RetrieverAgent  │          │
    │   total_count     │          │
    │ - RelevanceJudge  │          │
    │   relevant_count  │          │
    │   filter_rate     │          │
    └────────┬──────────┘          │
             │                      │
             ▼                      │
    ┌───────────────────┐          │
    │ Bad Case 判定      │          │
    │                   │          │
    │ 强 bad（任一满足）:│          │
    │ • hallucination   │          │
    │   _risk=high      │          │
    │ • consistency     │          │
    │   _score<0.3      │          │
    │ • retrieval       │          │
    │   _coverage=empty │          │
    │ • total≤3 且      │          │
    │   filter_rate≥50% │          │
    │                   │          │
    │ 弱 bad（初期关闭）:│          │
    │ • coverage=empty  │          │
    │   AND quality=med │          │
    └────────┬──────────┘          │
             │                      │
             └──────────┬───────────┘
                        │
                        ▼
               bad_cases: List[BadCase]
               traces: List[Dict]
```

---

## 五、diagnose 节点详解（诊断）

```
               bad_cases
                   │
                   ▼
         ┌──────────────────┐
         │ 遍历每个 bad case │
         └────────┬─────────┘
                  │
                  ▼
         ┌──────────────────────┐
         │ _extract_signals()    │
         │ 从 steps 提取信号     │
         │                      │
         │ RetrieverAgent:      │
         │   total_count        │
         │   matched_docs       │
         │                      │
         │ RelevanceJudgeAgent: │
         │   relevant_count     │
         │   filtered_count     │
         │   total_candidates   │
         │   filter_rate        │
         │                      │
         │ FactCheckerAgent:    │
         │   consistency_score  │
         │   hallucination_risk │
         │   suggestions_count  │
         └──────────┬───────────┘
                    │
                    ▼
         ┌──────────────────────────┐
         │  _judge_root_causes()     │
         │  规则判定根因（含互斥规则）│
         │                          │
         │  ┌────────────────────┐  │
         │  │ total_count ≤ 3   │  │
         │  │ 且 relevant ≤ 1   │──┼──→ retrieval_recall_low
         │  └────────────────────┘  │
         │                          │
         │  ┌────────────────────┐  │
         │  │ total_count ≥ 5   │  │
         │  │ 且 filter_rate≥60%│──┼──→ retrieval_precision_low
         │  └────────────────────┘  │    (互斥：total≤3 时不判定)
         │                          │
         │  ┌────────────────────┐  │
         │  │ consistency<0.5   │  │
         │  │ 且 risk=high      │──┼──→ hallucination
         │  └────────────────────┘  │    (不与 recall_low 互斥)
         └──────────┬───────────────┘
                    │
                    ▼
         ┌──────────────────────┐
         │ _llm_analyze()       │
         │ LLM 补充分析根因细节 │
         │ DeepSeek API         │
         │                      │
         │ 对每个根因调用 LLM： │
         │ "为什么会出现这个问题"│
         │ 输出 2-3 句诊断说明  │
         │                      │
         │ LLM 失败时降级：     │
         │ llm_analysis=None    │
         └──────────┬───────────┘
                    │
                    ▼
         ┌──────────────────────┐
         │ 单条模式增强（可选） │
         │                      │
         │ 规则未判定根因时，   │
         │ _step_by_step_analysis│
         │ 逐步骤回溯检查：     │
         │ • status=error →     │
         │   agent_error        │
         │ • FactChecker<0.5 →  │
         │   hallucination      │
         │ • Retriever=0 →      │
         │   retrieval_recall_low│
         │ • Judge filter≥60% → │
         │   precision_low      │
         └──────────┬───────────┘
                    │
                    ▼
          root_causes: List[RootCause]
```

### 根因互斥规则

```
    total_count ≤ 3 ──→ 仅判定 recall_low，不判定 precision_low
    total_count ≥ 5 ──→ 可命中 precision_low
    recall_low + hallucination ──→ 可共存（均标记为主根因）
```

---

## 六、orchestrate 节点详解（编排）

```
           root_causes
               │
               ▼
    ┌────────────────────────────────────────────────────────┐
    │                    决策表                               │
    │                                                        │
    │  根因                    → 触发 Worker 列表             │
    │  ──────────────────────────────────────────────────     │
    │  retrieval_recall_low   → RetrievalTuner               │
    │                           KBEnricher                    │
    │                           EmbeddingRebuilder (低优先级) │
    │                                                        │
    │  retrieval_precision_low→ RetrievalTuner               │
    │                           PromptAdjuster                │
    │                           EmbeddingRebuilder (低优先级) │
    │                                                        │
    │  hallucination          → PromptAdjuster                │
    │                           KBEnricher                    │
    └────────────────────────┬───────────────────────────────┘
                             │
                             ▼
    ┌────────────────────────────────────────────────────────┐
    │ 单条 trace 多根因 → 取 Worker 并集                      │
    │ 顺序执行，不并行                                        │
    │                                                        │
    │ 例：recall_low + hallucination                          │
    │ → RetrievalTuner, KBEnricher, EmbeddingRebuilder,      │
    │   PromptAdjuster                                       │
    └────────────────────────┬───────────────────────────────┘
                             │
                             ▼
              worker_plan: {
                "retrieval_recall_low": ["RetrievalTuner", ...],
                "_ordered": ["RetrievalTuner", "KBEnricher", ...]
              }
```

---

## 七、workers 节点详解

```
           worker_plan._ordered
               │
               ▼
    ┌──────────────────────────┐
    │ 按顺序遍历 Worker 列表   │
    │ 每种根因类型只调用一次   │
    └──────────┬───────────────┘
               │
    ┌──────────┼──────────────────────────────────────┐
    │          │                                      │
    ▼          ▼                                      ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│RetrievalTuner│  │PromptAdjuster│  │  KBEnricher  │  │Embedding     │  │IntentRule    │
│   完整实现   │  │   完整实现   │  │   完整实现   │  │Rebuilder     │  │Updater       │
│              │  │              │  │              │  │   预留       │  │   预留/二期  │
│ 输出两档：   │  │ 输出：       │  │ 输出：       │  │              │  │              │
│ script=参数  │  │ plan=方案    │  │ plan=方案    │  │ 仅在检索极低 │  │ 配合         │
│ 调整脚本     │  │ 建议描述     │  │ 建议描述     │  │ 时出建议     │  │ intent_      │
│ plan=策略    │  │ 改哪个prompt │  │ 缺失实体/    │  │ 重建索引或   │  │ misclassify  │
│ 变更建议     │  │ 改什么位置   │  │ 关键词列表   │  │ 更换模型     │  │ 根因(未实现) │
│              │  │ 2-3个备选    │  │ 补充什么内容 │  │              │  │              │
└──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘
```

### RetrievalTuner 详解

```
    retrieval_recall_low                 retrieval_precision_low
         │                                       │
         ▼                                       ▼
  ┌────────────────┐                   ┌────────────────┐
  │ script: 增加    │                   │ script: 降低    │
  │ top_k 到 15-20 │                   │ top_k 到 8     │
  │                │                   │                │
  │ plan: 切换策略 │                   │ plan: 启用      │
  │ semantic→hybrid│                   │ ReRanker 重排序 │
  └────────────────┘                   └────────────────┘
```

### PromptAdjuster 详解

```
    retrieval_precision_low              hallucination
         │                                    │
         ▼                                    ▼
  ┌─────────────────────┐           ┌─────────────────────┐
  │ 目标: RelevanceJudge │           │ 目标: Synthesizer    │
  │ 评分 prompt          │           │ 生成 prompt          │
  │                     │           │                     │
  │ 放宽评分标准：       │           │ 强化防幻觉约束：    │
  │ "仅保留高度相关"    │           │ "基于检索内容回答"  │
  │        ↓            │           │        ↓            │
  │ "保留有直接或间接   │           │ "严格基于检索内容，  │
  │  关联的内容"        │           │  不添加检索外信息"  │
  │                     │           │                     │
  │                     │           │ 增加引用要求：      │
  │                     │           │ 每个事实性陈述      │
  │                     │           │ 必须标注来源文档    │
  └─────────────────────┘           └─────────────────────┘
```

### KBEnricher 详解

```
    retrieval_recall_low                 hallucination
         │                                    │
         ▼                                    ▼
  ┌─────────────────────┐           ┌─────────────────────┐
  │ 检索仅返回 N 条，    │           │ 一致性评分低，       │
  │ 相关 M 条            │           │ 答案超出检索范围     │
  │                     │           │                     │
  │ 缺失关键词：         │           │ 缺失实体：           │
  │ • 知识库可能缺少     │           │ • 检索内容覆盖不足   │
  │   相关文档           │           │ • 模型可能依赖       │
  │ • 部分内容未被索引   │           │   自身知识补全       │
  │                     │           │                     │
  │ 建议：检查文档入库   │           │ 建议：补充上传       │
  │ 覆盖，优化切片策略   │           │ 对应领域知识文档     │
  └─────────────────────┘           └─────────────────────┘
```

---

## 八、report 节点详解

```
           root_causes + worker_outputs
                    │
           ┌────────┴────────┐
           │                 │
     mode=batch        mode=single
           │                 │
           ▼                 ▼
  ┌──────────────────┐ ┌──────────────────┐
  │ 批量诊断报告      │ │ 单条诊断报告      │
  │                  │ │                  │
  │ 1. 概览          │ │ 1. 概览          │
  │   - trace 总数   │ │   - trace_id     │
  │   - bad case 数  │ │   - 用户问题     │
  │   - bad rate     │ │   - 执行状态     │
  │   - 根因分布     │ │   - 总耗时       │
  │                  │ │                  │
  │ 2. 根因诊断详情  │ │ 2. 逐步骤回溯    │
  │   - 按根因分组   │ │   ✅/⚠️ 标记异常 │
  │   - trace列表    │ │   Agent×指标明细 │
  │   - 证据+LLM分析 │ │                  │
  │                  │ │ 3. 根因定位      │
  │ 3. 优化建议      │ │   - 根因+证据    │
  │   - 按根因分组   │ │   - LLM 分析     │
  │   - Worker 输出  │ │                  │
  │   - 脚本/方案    │ │ 4. 优化建议      │
  │                  │ │   - Worker 输出  │
  │ 4. 后续观察项    │ │   - 脚本/方案    │
  │   - 高过滤率弱信号│ │                  │
  │   - 中等幻觉风险 │ │                  │
  └────────┬─────────┘ └────────┬─────────┘
           │                     │
           └──────────┬──────────┘
                      │
                      ▼
         ┌───────────────────────────┐
         │ 双通道持久化              │
         │                           │
         │ 1. metrics.db             │
         │    diagnosis_reports 表   │
         │    suggestions 表         │
         │                           │
         │ 2. Markdown 文件          │
         │    /optimization_report/  │
         │    YYYY-MM-DD-HHmm-{mode} │
         │    .md                    │
         └───────────────────────────┘
```

### 异常步骤判定

| Agent | 异常条件 | 含义 |
|-------|----------|------|
| FactCheckerAgent | consistency_score < 0.5 | 答案一致性低 |
| RetrieverAgent | total_count == 0 | 检索无结果 |
| RelevanceJudgeAgent | filter_rate ≥ 60% | 过滤率过高 |

### 弱信号观察项

| 信号类型 | 条件 | 说明 |
|----------|------|------|
| high_filter_rate | 40% ≤ filter_rate < 60% | 接近阈值，建议持续关注 |
| medium_hallucination_risk | 0.4 ≤ consistency_score < 0.5 | 接近幻觉阈值 |

---

## 九、数据模型

### diagnosis_reports 表

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 ID |
| report_id | TEXT UNIQUE | 报告唯一标识 |
| mode | TEXT | "batch" / "single" |
| input_params | TEXT (JSON) | 输入参数 |
| trace_count | INTEGER | 分析的 trace 数量 |
| bad_case_count | INTEGER | bad case 数量 |
| root_causes | TEXT (JSON) | 根因分布统计 |
| created_at | TEXT | 创建时间 |
| markdown_path | TEXT | Markdown 文件路径 |

### suggestions 表

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 ID |
| report_id | TEXT FK | 关联报告 ID |
| root_cause | TEXT | 对应根因 |
| worker_name | TEXT | Worker 名称 |
| suggestion_type | TEXT | "script" / "plan" |
| content | TEXT (JSON) | 建议内容 |
| status | TEXT | "pending" / "adopted" / "ignored" |
| created_at | TEXT | 创建时间 |

---

## 十、入口与接口

### HTTP API

```
POST /api/optimize
├── mode: "batch" | "single"
├── time_range: "7d" | "24h" | ... (批量模式)
├── trace_id: "abc123" (单条模式)
└── limit: 100 (批量模式)
→ {report_id, status}

GET /api/optimize/reports?limit=10
→ {reports: [{report_id, mode, bad_case_count, created_at}]}

GET /api/optimize/reports/{report_id}
→ 完整报告内容（含 suggestions 列表）
```

### CLI

```bash
python -m backend.optimization run --time-range 7d           # 批量诊断
python -m backend.optimization run --trace-id abc123         # 单条诊断
python -m backend.optimization reports --limit 10            # 历史报告列表
python -m backend.optimization report <report_id>            # 报告详情
```

### 前端

- 新增"优化诊断" tab
- 手动触发按钮（选批量/单条，输入参数）
- 报告详情：`st.markdown` 直接渲染 Markdown 报告

---

## 十一、根因与 Worker 映射总览

```
┌───────────────────────────────────────────────────────────────────┐
│                        根因诊断 → Worker 映射                      │
│                                                                   │
│   retrieval_recall_low ──┬── RetrievalTuner (script + plan)      │
│   (total≤3, relevant≤1) ├── KBEnricher (plan)                    │
│                          └── EmbeddingRebuilder (plan, 预留)      │
│                                                                   │
│   retrieval_precision_low── RetrievalTuner (script + plan)       │
│   (total≥5, filter≥60%)  ├── PromptAdjuster (plan)               │
│                           └── EmbeddingRebuilder (plan, 预留)     │
│                                                                   │
│   hallucination ─────────┬── PromptAdjuster (plan)               │
│   (consistency<0.5,      └── KBEnricher (plan)                    │
│    risk=high)                                                     │
│                                                                   │
│   intent_misclassify ──── IntentRuleUpdater (二期，未实现)        │
│   agent_error ─────────── 逐步骤回溯定位 (单条模式增强)           │
└───────────────────────────────────────────────────────────────────┘
```

---

## 十二、模块结构

```
backend/optimization/
├── __init__.py
├── __main__.py                  # CLI 入口（委托 cli.py）
├── engine.py                    # LangGraph StateGraph 定义与编排
├── state.py                     # State / BadCase / RootCause / WorkerOutput
├── db.py                        # SQLite 读取 + 报告表写入
├── report.py                    # Markdown 报告生成
├── cli.py                       # CLI 命令实现
├── nodes/
│   ├── __init__.py
│   ├── patrol.py                # 巡检节点
│   ├── diagnostician.py         # 诊断节点（信号提取+规则判定+LLM分析）
│   ├── orchestrator.py          # 编排节点（决策表）
│   └── reporter.py              # 报告生成节点
└── workers/
    ├── __init__.py
    ├── retrieval_tuner.py       # 检索参数优化（完整实现）
    ├── prompt_adjuster.py       # Prompt 优化（完整实现）
    ├── kb_enricher.py           # 知识库补充（完整实现）
    ├── embedding_rebuilder.py   # Embedding 重建建议（预留）
    └── intent_rule_updater.py   # 意图规则优化（预留/二期）
```

---

*文档更新时间：2026-05-17*
