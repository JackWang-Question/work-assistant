# RetrieverAgent 查询改写与重排功能修改报告

## 修改概述

为 RetrieverAgent 和 RelevanceJudgeAgent 添加了 LLM 增强能力，实现：
1. **查询改写**：将口语化问题转换为精准检索词
2. **LLM 重排**：对候选切片进行精细相关性打分
3. **智能触发**：根据查询特征决定是否启用 LLM 增强
4. **结果缓存**：避免相同问题重复调用 LLM

---

## 文件修改清单

### 1. `backend/agents/retriever.py` ✅ 重构

**新增方法：**

| 方法 | 功能 |
|------|------|
| `_should_rewrite(question)` | 判断是否需要查询改写 |
| `_rewrite_query(question)` | LLM 查询改写，返回 2-3 个检索变体 |
| `_should_rerank(question, candidates)` | 判断是否需要 LLM 重排 |
| `set_llm_model(model_name, config)` | 设置 LLM 模型（用于改写） |

**新增配置：**

```python
self.rewrite_enabled = True          # 是否启用查询改写
self.rewrite_cache_ttl = 3600       # 改写缓存时间（秒）
self.min_query_length = 4           # 触发改写的最小查询长度
self.max_rewrite_queries = 3        # 改写生成的最大查询数
```

**新增口语化词汇模式：**

```python
COLLOQUIAL_PATTERNS = [
    r'咋', r'咋样', r'咋说',      # 方言
    r'啥', r'啥是', r'有啥',      # 口语
    r'那个', r'上次', r'刚才',    # 指代不明
    r'怎么说', r'怎么弄', r'怎么搞', # 动作模糊
]
```

**检索流程变更：**

```
原始问题 → [判断是否需要改写] 
              ↓ Yes                ↓ No
         LLM改写(2-3变体)      直接检索
              ↓                    ↓
         并行检索(原始+改写)    混合检索
              ↓                    ↓
         合并去重 → [标记是否需要重排]
                        ↓
                   返回候选列表
```

---

### 2. `backend/agents/relevance_judge.py` ✅ 重构

**新增方法：**

| 方法 | 功能 |
|------|------|
| `_llm_rerank(question, candidates)` | LLM 批量重排打分 |
| `_rerank_batch(question, batch)` | 单批次重排（最多 5 个候选） |
| `_rule_score(question, candidates)` | 规则打分（原有逻辑） |
| `set_llm_model(model_name, config)` | 设置 LLM 模型（用于重排） |

**新增配置：**

```python
self.rerank_enabled = True           # 是否启用 LLM 重排
self.rerank_threshold = 5            # 触发重排的最小候选数
self.min_relevance_score = 0.1       # 最低相关性阈值
self.rerank_batch_size = 5           # 每次重排的候选数量
```

**打分流程：**

```
候选列表 → 检查 _need_rerank 标记
              ↓ Yes                ↓ No
         LLM 重排打分          规则打分
         (0-1 分数)           (关键词匹配)
              ↓                    ↓
         过滤低分 → 按分数排序 → 返回
```

---

### 3. `backend/utils/cache.py` ✅ 更新

**LRUCache 增强：**

```python
# 新增 TTL 参数支持
def set(self, key: str, value: Any, ttl: int = None) -> None:
    """
    参数：
        ttl: 过期时间（秒），不指定则使用默认值
    """
```

**新增缓存实例：**

```python
# 查询改写缓存
query_rewrite_cache = LRUCache(max_size=500, ttl_seconds=3600)
```

---

### 4. `backend/models/plugins.py` ✅ 新增

**新增类：**

```python
class QwenChatModel(LLMModel):
    """
    千问对话模型实现（用于查询改写和重排）
    
    特点：
    - 低成本（约 0.001元/1K tokens）
    - 快速响应
    - OpenAI 兼容 API
    """
```

---

## 触发条件

### 查询改写触发条件（满足任一）

| 条件 | 说明 |
|------|------|
| 问题过短 | `len(question) < 4` |
| 口语化词汇 | 包含"咋"、"啥"、"那个"等 |
| 指代词 | 包含"上次"、"刚才"、"这个" |
| LLM 已配置 | `self.llm_model is not None` |

### LLM 重排触发条件（同时满足）

| 条件 | 说明 |
|------|------|
| 候选数量 | `len(candidates) > 5` |
| 来源分散 | 来源文档数 >= 3 |
| LLM 已配置 | `self.llm_model is not None` |

---

## 成本控制

| 策略 | 实现 |
|------|------|
| 条件触发 | 只在检测到口语化/指代不明时调用 LLM |
| 低成本模型 | 推荐 DeepSeek-Chat 或 Qwen-8B |
| 结果缓存 | 相同问题复用改写结果（TTL 1小时） |
| 批量处理 | 重排时每批 5 个候选，减少调用次数 |

---

## 使用示例

```python
from backend.agents.retriever import RetrieverAgent
from backend.agents.relevance_judge import RelevanceJudgeAgent

# 初始化
retriever = RetrieverAgent()
relevance_judge = RelevanceJudgeAgent()

# 配置 LLM（查询改写）
retriever.set_llm_model("qwen-chat", {
    "api_key": "your-siliconflow-key",
    "model_name": "Qwen/Qwen3-8B"
})

# 配置 LLM（重排）- 可以共用同一个模型
relevance_judge.set_llm_model("qwen-chat", {
    "api_key": "your-siliconflow-key"
})

# 使用
question = "上次那份报销政策咋说的？"
candidates = retriever.retrieve(question, {"max_results": 10})
relevant = relevance_judge.judge(question, candidates)
```

---

## 注意事项

1. **LLM 未配置时**：自动降级到规则模式，不影响基本功能
2. **改写失败时**：使用原始查询继续检索
3. **重排失败时**：使用规则打分结果
4. **缓存清理**：可通过 `clear_all_caches()` 清空所有缓存

---

## 后续优化建议

1. 支持自定义口语化词汇模式
2. 添加改写质量评估（相关性反馈）
3. 支持专用 reranker 模型（如 BGE-reranker）
4. 添加改写结果的可观测性（日志、指标）
