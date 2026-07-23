# TaskRouterAgent LLM 增强版实现报告

## 修改概述

为 TaskRouterAgent 添加了完整的 LLM 增强能力，实现：
1. **复杂度评分触发**：智能判断是否使用 LLM
2. **LLM 意图解析**：分解复合意图为子任务
3. **规则兜底**：LLM 失败时自动降级
4. **并行执行**：支持子任务并行执行
5. **完整可观测性**：日志记录和错误追踪

---

## 文件变更清单

### 新增文件

| 文件 | 说明 |
|------|------|
| `backend/config/intent_config.py` | 意图配置系统（配置驱动、插件扩展） |
| `backend/agents/complexity_scorer.py` | 复杂度评估器（评分机制） |
| `backend/models/routing_plan.py` | 路由计划数据结构 |
| `backend/agents/router_prompts.py` | LLM Prompt 设计 |
| `backend/agents/router_validator.py` | 输出验证器（依赖校验） |
| `backend/agents/task_executor.py` | 任务执行器（并行执行） |

### 修改文件

| 文件 | 变更 |
|------|------|
| `backend/agents/task_router.py` | ✅ 完全重构 |

---

## 核心组件

### 1. IntentRegistry（意图注册中心）

```python
from backend.config.intent_config import intent_registry

# 注册自定义意图
intent_registry.register(IntentConfig(
    intent_type="approval",
    description="审批流程",
    agents=["RetrieverAgent", "ApprovalAgent"],
    default_parameters={"search_type": "bm25"},
    keywords=["审批", "批准", "审核"]
))

# 获取意图对应的 Agent
agents = intent_registry.get_agents("comparison")
# → ["RetrieverAgent", "RelevanceJudgeAgent", "SynthesizerAgent", "FactCheckerAgent"]
```

### 2. ComplexityScorer（复杂度评估器）

```python
from backend.agents.complexity_scorer import ComplexityScorer

scorer = ComplexityScorer(llm_threshold=0.6)
should_use, score, details = scorer.should_use_llm("帮我查下工资政策，再对比一下去年有啥变化")
# → should_use=True, score=0.75, details={...}
```

评分维度：
- 复合意图模式（"再...一下"、"先...再"）
- 时间对比模式（"去年"、"变化"）
- 多问句模式（多个问号）
- 简单模式减分（短单句）
- 长度因子

### 3. RouterValidator（输出验证器）

```python
from backend.agents.router_validator import RouterValidator

validator = RouterValidator()
is_valid, result, error = validator.validate(llm_response, question)
```

验证内容：
- JSON 格式正确性
- 必要字段存在性
- 依赖关系一致性
- 无循环依赖（拓扑排序）
- 自动修复常见错误

### 4. TaskExecutor（任务执行器）

```python
from backend.agents.task_executor import TaskExecutor

executor = TaskExecutor(timeout=15.0)
executor.register_agent("RetrieverAgent", retriever)
executor.register_agent("SynthesizerAgent", synthesizer)

result = executor.execute(plan)
```

特性：
- 并行执行（asyncio.gather）
- 超时控制
- 状态追踪
- 结果聚合

---

## 使用示例

```python
from backend.agents.task_router import TaskRouterAgent
from backend.agents.task_executor import TaskExecutor
from backend.agents.retriever import RetrieverAgent
from backend.agents.relevance_judge import RelevanceJudgeAgent
from backend.agents.synthesizer import SynthesizerAgent
from backend.agents.fact_checker import FactCheckerAgent

# 初始化路由器
router = TaskRouterAgent(llm_threshold=0.6)
router.set_llm_model("deepseek-chat", {
    "api_key": "your-api-key"
})

# 初始化执行器
executor = TaskExecutor(timeout=15.0)
executor.register_agent("RetrieverAgent", RetrieverAgent())
executor.register_agent("RelevanceJudgeAgent", RelevanceJudgeAgent())
executor.register_agent("SynthesizerAgent", SynthesizerAgent())
executor.register_agent("FactCheckerAgent", FactCheckerAgent())

# 路由分析
question = "帮我查下工资政策，再对比一下去年有啥变化"
plan = router.route(question)

print(f"意图: {plan.intent}")
print(f"子任务数: {len(plan.subtasks)}")
print(f"执行顺序: {plan.execution_order}")
print(f"使用LLM: {plan.llm_used}")

# 执行计划
result = executor.execute(plan)
print(f"最终结果: {result['final_result']}")
```

---

## 执行流程

```
用户问题："帮我查下工资政策，再对比一下去年有啥变化"
                ↓
        [复杂度评估] → score=0.75 > 0.6
                ↓
        [LLM 路由解析]
                ↓
{
    "intent": "composite",
    "subtasks": [
        {"id": "task_1", "intent": "retrieval", "search_terms": "工资政策 规定"},
        {"id": "task_2", "intent": "retrieval", "search_terms": "去年 工资政策 变化"},
        {"id": "task_3", "intent": "comparison", "depends_on": ["task_1", "task_2"]}
    ],
    "execution_order": [["task_1", "task_2"], ["task_3"]]
}
                ↓
        [并行执行 task_1 和 task_2]
                ↓
        [串行执行 task_3]
                ↓
        返回对比结果
```

---

## 配置选项

### 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `ROUTER_USE_LLM` | true | 是否启用 LLM 路由 |
| `ROUTER_USE_CACHE` | true | 是否启用缓存 |
| `ROUTER_LLM_TIMEOUT` | 3.0 | LLM 超时时间（秒） |
| `ROUTER_LLM_RETRIES` | 1 | LLM 重试次数 |

### 代码配置

```python
router = TaskRouterAgent(
    llm_threshold=0.6  # 复杂度阈值
)
router.use_llm = True
router.use_cache = True
router.llm_timeout = 3.0
```

---

## 关键优化点

| 优化项 | 实现 |
|--------|------|
| **触发条件** | 复杂度评分机制（0-1），阈值 0.6 |
| **Prompt设计** | LLM 只输出意图，Agent 映射内置 |
| **输出验证** | 拓扑排序检测循环依赖 |
| **并行执行** | asyncio.gather + 线程池 |
| **成本控制** | 缓存、超时、重试 |
| **可观测性** | trace_id, score, llm_used, latency_ms |
| **可扩展性** | IntentRegistry 配置驱动 |

---

## 兼容性

### 旧接口兼容

```python
# 旧接口仍可使用
plan = router.route(question)

# 兼容旧属性
description = router.get_intent_description("comparison")
```

### 单任务场景

```python
# 简单问题直接返回单任务计划
question = "工资政策是什么？"
plan = router.route(question)
# → intent="retrieval", subtasks=[task_1]
```

---

## 注意事项

1. **LLM 未配置时**：自动降级到规则路由
2. **LLM 解析失败时**：自动降级到规则路由
3. **依赖循环时**：验证失败，使用规则路由
4. **执行超时**：单个任务失败不影响其他任务

---

## 后续优化建议

1. 添加极轻量模型快速分类（QUICK_CLASSIFY_PROMPT）
2. 支持更多意图类型（审批、提醒等）
3. 添加路由结果反馈机制
4. 集成到可观测性系统（MetricsCollector）
