# 项目架构不足分析报告

**生成日期**: 2026-05-03  
**更新日期**: 2026-05-03  
**项目名称**: 办公智能助手 (work-assistant)  
**分析范围**: 后端架构、Agent 设计、安全规范、可观测性、工程化

---

## 🔄 改进进度跟踪

| 问题 | 状态 | 完成日期 |
|------|------|----------|
| RetrieverAgent 职责越界 | ✅ 已修复 | 2026-05-03 |
| Token 消耗未记录 | ✅ 已修复 | 2026-05-03 |
| 缺少延迟分位数统计 | ✅ 已修复 | 2026-05-03 |
| Prompt 散落在代码中 | ✅ 已修复 | 2026-05-03 |
| 编排逻辑与 Agent 耦合 | ⏳ 待处理 | - |
| Agent 输入输出未强制 Schema | ⏳ 待处理 | - |
| 高风险操作无确认闸门 | ⏳ 待处理 | - |

---

## 一、架构规范：边界清晰，各司其职

### ✅ 做得好的方面

- Agent 拆分合理：TaskRouter、Retriever、RelevanceJudge、Synthesizer、FactChecker 职责相对清晰
- 有结构化的数据模型：`RoutingPlan`、`SubTask` 使用了 Pydantic dataclass

### ❌ 存在的问题

| 问题 | 位置 | 说明 |
|------|------|------|
| **编排逻辑与 Agent 耦合** | `api.py:329-401` | 查询流程在 API 层硬编码，顺序执行逻辑散落在 endpoint 中，没有独立的 Orchestrator |
| **Agent 职责越界** | `retriever.py` | RetrieverAgent 同时负责：文档识别、查询改写、向量检索、BM25检索、去重，职责过多 |
| **状态管理混乱** | `vector_store.py:19-20` | 使用类级别的共享实例 `_shared_client`，违背无状态原则，导致删除后状态不一致 |

```python
# api.py - 编排逻辑应该抽离到独立的 Orchestrator
# 当前问题：流程硬编码在API层
task_plan = task_router.route(question)  # 步骤1
candidates = retriever.retrieve(...)      # 步骤2
relevant_chunks = relevance_judge.judge(...)  # 步骤3
draft = synthesizer.synthesize(...)       # 步骤4
final_answer, feedback = fact_checker.check(...)  # 步骤5
```

**改进建议**:
- 创建 `QueryOrchestrator` 类，封装查询流程编排
- RetrieverAgent 拆分为：`DocumentRecognizer`、`QueryRewriter`、`HybridRetriever`
- 移除类级别共享实例，改为依赖注入

---

## 二、交互规范：结构化输入输出

### ✅ 做得好的方面

- `RoutingPlan` 和 `SubTask` 使用了 dataclass 结构化
- 有输出验证器 `RouterValidator`

### ❌ 存在的问题

| 问题 | 位置 | 说明 |
|------|------|------|
| **Agent 输入输出未强制 Schema** | `synthesizer.py:72` | `synthesize(question, relevant_chunks)` 输入是裸 `str` 和 `List[Dict]`，没有 Pydantic Schema |
| **返回值类型不统一** | 多处 | 有的返回 `Dict`，有的返回 `tuple`，有的返回 `str` |
| **错误只 print 不传递** | `task_router.py:175` | `print(f"[{self.name}] LLM 路由异常: {e}")` 后返回 `None`，上层无法区分"失败"和"空结果" |

```python
# synthesizer.py - 缺少结构化输入输出
def synthesize(self, question: str, relevant_chunks: List[Dict[str, Any]], ...) -> str:
    # 应该定义为：
    # def synthesize(self, input: SynthesizeInput) -> SynthesizeOutput

# fact_checker.py - 返回 tuple，类型不明确
def check(self, answer_draft: str, context_chunks: List[Dict]) -> tuple:
    # 应该返回结构化的 FactCheckResult
```

**改进建议**:
- 为所有 Agent 定义 `XxxInput` 和 `XxxOutput` Schema
- 统一返回结构：`AgentResult(status, data, error)`
- 错误传递包含：`error_type`、`error_message`、`recoverable`

---

## 三、安全与可控性规范

### ❌ 严重问题

| 问题 | 位置 | 说明 |
|------|------|------|
| **无人工确认闸门** | `api.py:221-226` | 删除文档直接执行，无二次确认（前端有确认，但后端无保护） |
| **无输入输出校验** | `router_prompts.py` | LLM 输出只做格式验证，无安全审核 |
| **API Key 硬编码环境变量** | `main.py:77-81` | 密钥通过环境变量传递，但没有密钥轮换或加密存储机制 |
| **CORS 配置过宽** | `main.py:27-33` | `allow_origins=["*"]` 允许任意来源，生产环境危险 |

```python
# api.py - 删除无人工确认
@router.delete("/documents/{stored_name}")
async def delete_document(stored_name: str):
    # 缺少：高风险操作标记、审计日志、操作确认
    vector_store.delete_by_source(stored_name)  # 直接删除
```

**改进建议**:
- 高风险操作添加 `requires_confirmation` 装饰器
- 添加 LLM 输出安全审核层（检查越权、泄露、有害内容）
- CORS 配置从环境变量读取白名单
- API Key 使用密钥管理服务（如 HashiCorp Vault）

---

## 四、可观测性规范

### ✅ 做得好的方面

- 有 `trace_id` 贯穿全流程
- 有 `MetricsCollector` 收集指标
- 有轨迹可视化 `TraceVisualizer`

### ❌ 存在的问题

| 问题 | 位置 | 说明 |
|------|------|------|
| **Token 消耗未记录** | 多处 | LLM 调用没有记录 token 使用量，无法计算成本 |
| **Agent 内部日志不统一** | 各 Agent 文件 | 混用 `print()` 和 `logger`，缺乏结构化日志 |
| **缺少关键指标** | `metrics_collector.py` | 没有 P50/P95/P99 延迟分位数，没有 Token 成本追踪 |

```python
# task_router.py - 只有 print，没有结构化日志
print(f"[{self.name}] 路由完成: {json.dumps(log_data, ensure_ascii=False)}")
# 应该用：logger.info("routing_completed", extra=log_data)
```

**改进建议**:
- LLM 调用记录：`prompt_tokens`、`completion_tokens`、`total_cost`
- 统一使用 `structlog` 结构化日志
- 添加延迟分位数统计（P50/P95/P99）
- 用户反馈收集（点赞/踩）

---

## 五、工程化与迭代规范

### ❌ 严重问题

| 问题 | 位置 | 说明 |
|------|------|------|
| **Prompt 散落在代码中** | `router_prompts.py`, `synthesizer.py` 等 | Prompt 硬编码在.py文件中，缺少版本管理和 A/B 测试能力 |
| **无 Prompt 回滚机制** | 整体架构 | Prompt 修改后无法回滚，没有 Git 版本化管理 |
| **降级策略不完整** | `synthesizer.py:111-113` | 只有简单降级，没有模型降级链（如 DeepSeek 失败后降级到本地模型） |
| **模型配置硬编码** | `main.py:67-119` | 模型选择直接写在代码中，没有配置中心 |

```python
# synthesizer.py - Prompt 硬编码在代码中
prompt = f"基于以下文档内容回答问题:\n\n{context}\n\n问题: {question}"
# 应该：从 prompts/ 目录加载，支持版本管理

# main.py - 模型配置硬编码
synthesizer.set_llm_model("deepseek-chat", {...})
# 应该：从配置文件/yaml 加载，支持热切换
```

**改进建议**:
- 创建 `prompts/` 目录，按版本管理 Prompt 文件
- 实现 `PromptManager` 支持 A/B 测试和回滚
- 模型配置外置到 `config/models.yaml`
- 实现降级链：云端模型 → 本地模型 → 规则兜底

---

## 六、改进建议优先级

| 优先级 | 改进项 | 影响 | 预估工时 |
|--------|--------|------|----------|
| 🔴 **P0** | 创建 `QueryOrchestrator` 解耦编排逻辑 | 架构核心改进 | 2-3 天 |
| 🔴 **P0** | 统一 Agent 输入输出 Schema（Pydantic） | 类型安全、可维护性 | 1-2 天 |
| 🟡 **P1** | 标准化错误传递机制（status + error_type） | 生产可观测性 | 1 天 |
| 🟡 **P1** | 将 Prompt 抽离到独立目录，支持版本管理 | 迭代效率 | 1 天 |
| 🟡 **P1** | 添加 Token 消耗记录和成本追踪 | 成本控制 | 1 天 |
| 🟢 **P2** | 高风险操作人工确认闸门 | 安全合规 | 0.5 天 |
| 🟢 **P2** | CORS 收窄、输入输出安全审核 | 安全加固 | 0.5 天 |
| 🟢 **P2** | 实现模型降级链 | 系统稳定性 | 1 天 |

---

## 七、附录：关键文件清单

| 文件路径 | 主要职责 | 问题数 |
|----------|----------|--------|
| `backend/api.py` | API 路由、编排逻辑 | 3 |
| `backend/agents/task_router.py` | 意图路由 | 2 |
| `backend/agents/retriever.py` | 混合检索 | 2 |
| `backend/agents/synthesizer.py` | 答案生成 | 2 |
| `backend/agents/relevance_judge.py` | 相关性判断 | 1 |
| `backend/agents/fact_checker.py` | 事实核查 | 1 |
| `backend/main.py` | 应用初始化 | 2 |
| `backend/utils/vector_store.py` | 向量存储 | 1 |
| `backend/models/routing_plan.py` | 数据模型 | 0 |
| `backend/agents/router_prompts.py` | Prompt 定义 | 1 |

---

## 八、总结

本项目在 Agent 拆分和数据模型设计上有良好基础，但在以下方面存在明显不足：

1. **架构层面**：编排逻辑与业务逻辑耦合，Agent 职责边界不够清晰
2. **工程规范**：Prompt 管理、错误处理、日志记录缺乏标准化
3. **安全合规**：缺少高风险操作的二次确认和安全审核
4. **可观测性**：Token 成本追踪缺失，延迟分位数统计不完整

建议按 P0 → P1 → P2 优先级逐步改进，预计总工时 8-10 天可完成核心改进。

---

*报告生成工具: Claude Code*  
*分析模型: claude-opus-4-7*
