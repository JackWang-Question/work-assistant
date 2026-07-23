# 待办：统一 Agent 输入输出 Schema（Pydantic）

**状态**：✅ 已完成  
**优先级**：P0（trace 增强的前置依赖）  
**完成日期**：2026-05-04

---

## 一、目标

将所有 Agent 的输入输出统一为 Pydantic Schema，实现：
1. 类型安全：自动校验输入输出
2. 可观测性：trace 记录一行代码搞定 `result.model_dump()`
3. IDE 支持：完整的类型提示和自动补全

---

## 二、当前状态

| Agent | 输入类型 | 输出类型 | 状态 |
|-------|----------|----------|------|
| TaskRouterAgent | `RouterInput` | `RouterOutput`（Pydantic） | ✅ 已统一 |
| RetrieverAgent | `RetrieverInput` | `RetrieverOutput` | ✅ 已统一 |
| RelevanceJudgeAgent | `JudgeInput` | `JudgeOutput` | ✅ 已统一 |
| SynthesizerAgent | `SynthesizerInput` | `SynthesizerOutput` | ✅ 已统一 |
| FactCheckerAgent | `FactCheckInput` | `FactCheckOutput` | ✅ 已统一 |

**结果**：所有 Agent 均已使用 Pydantic Schema，统一继承 `AgentResult` 基类。

---

## 三、迁移方案

### 3.1 修改 `schemas.py`

将 `RouterOutput` 与 `RoutingPlan` 合并：

```python
class RouterOutput(AgentResult):
    """路由器输出（合并原 RoutingPlan）"""
    intent: str = Field(default="unknown", description="识别的意图")
    subtasks: List[SubTaskSchema] = Field(default_factory=list, description="子任务列表")
    execution_order: List[List[str]] = Field(default_factory=list, description="执行顺序")
    reasoning: str = Field(default="", description="路由推理说明")
    score: float = Field(default=0.0, description="复杂度评分")
    llm_used: bool = Field(default=False, description="是否使用LLM")

class SubTaskSchema(BaseModel):
    """子任务 Schema"""
    id: str
    intent: str
    description: str
    search_terms: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    depends_on: List[str] = Field(default_factory=list)
```

### 3.2 修改 `task_router.py`

```python
# 修改前
def route(self, question: str, trace_id: str = None) -> RoutingPlan:

# 修改后
def route(self, input_data: RouterInput) -> RouterOutput:
```

### 3.3 修改 `api.py` 调用方

```python
# 修改前
task_plan = task_router.route(question)

# 修改后
router_input = RouterInput(question=question, trace_id=trace_id)
task_plan = task_router.route(router_input)
```

### 3.4 废弃 `routing_plan.py`

迁移完成后，`backend/models/routing_plan.py` 可删除或保留为兼容层。

---

## 四、文件修改清单

| 文件 | 操作 | 改动量 |
|------|------|--------|
| `backend/models/schemas.py` | 修改 | +15 行 |
| `backend/agents/task_router.py` | 修改 | ~20 行 |
| `backend/api.py` | 修改 | ~5 行 |
| `backend/models/routing_plan.py` | 废弃/删除 | - |

---

## 五、验证方案

```bash
# 运行路由测试
pytest tests/test_task_router.py

# 手动验证
curl -X POST http://localhost:8000/api/v1/query \
  -d "question=某基金的管理人是谁"
```

---

## 六、风险点

| 风险 | 应对 |
|------|------|
| 其他模块依赖 `RoutingPlan` | 全局搜索后统一修改 |
| dataclass 序列化行为不同 | Pydantic 兼容 dataclass，风险低 |

---

*文档创建日期：2026-05-03*
