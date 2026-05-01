# 缓存机制设计报告

> 本报告详细解析办公智能助手的缓存系统架构与实现原理。

---

## 目录

1. [系统架构概览](#1-系统架构概览)
2. [缓存类型详解](#2-缓存类型详解)
3. [四种全局缓存实例](#3-四种全局缓存实例)
4. [核心算法解析](#4-核心算法解析)
5. [缓存装饰器](#5-缓存装饰器)
6. [实际应用场景](#6-实际应用场景)
7. [缓存管理 API](#7-缓存管理-api)
8. [设计优势与最佳实践](#8-设计优势与最佳实践)

---

## 1. 系统架构概览

### 1.1 缓存层级结构

```
┌─────────────────────────────────────────────────────────────────┐
│                        用户请求                                  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    查询缓存 (query_cache)                         │
│              缓存完整的查询结果，相同问题直接返回                    │
│                    [内存 · 500条 · 30分钟]                        │
└─────────────────────────────────────────────────────────────────┘
                              │ 未命中
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    向量缓存 (vector_cache)                        │
│              缓存向量检索结果，相同查询向量复用                      │
│                   [内存 · 1000条 · 60分钟]                       │
└─────────────────────────────────────────────────────────────────┘
                              │ 未命中
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                  嵌入缓存 (embedding_cache)                       │
│              缓存文本的向量表示，避免重复调用 Embedding API          │
│                   [内存 · 2000条 · 2小时]                        │
└─────────────────────────────────────────────────────────────────┘
                              │ 未命中
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                  文档缓存 (document_cache)                        │
│              持久化文档处理结果，重启后仍可用                        │
│                   [磁盘 · 无限 · 24小时]                         │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
                    ┌──────────────┐
                    │  实际计算/调用  │
                    └──────────────┘
```

### 1.2 缓存命中的收益

| 缓存层级 | 命中后节省 | 命中率影响因素 |
|----------|------------|----------------|
| query_cache | 完整 RAG 流程（2-5秒） | 用户重复提问频率 |
| vector_cache | 向量检索（0.1-0.5秒） | 相似问题频率 |
| embedding_cache | Embedding API 调用（0.5-1秒）+ 费用 | 相同文本频率 |
| document_cache | 文档解析（1-10秒） | 相同文档上传频率 |

---

## 2. 缓存类型详解

### 2.1 LRUCache（内存缓存）

**文件位置**: `backend/utils/cache.py`

**LRU 概念图解**：

```
访问顺序: A → B → C → D → E → B（再次访问）

初始状态:
┌───┬───┬───┬───┬───┐
│ A │ B │ C │ D │ E │  ← 最旧（将被淘汰）
└───┴───┴───┴───┴───┘
  ↑                   ↑
 最早加入             最新加入

访问 B 后（B 移到末尾）:
┌───┬───┬───┬───┬───┐
│ A │ C │ D │ E │ B │
└───┴───┴───┴───┴───┘
  ↑                   ↑
  最旧                最新（最近使用）

容量满时，淘汰 A:
┌───┬───┬───┬───┬───┐
│ C │ D │ E │ B │ F │  ← 新加入 F
└───┴───┴───┴───┴───┘
```

**类结构**：

```python
class LRUCache:
    """
    线程安全的 LRU 缓存实现
    
    特性：
        - 自动淘汰最近最少使用的条目
        - 支持过期时间设置（TTL）
        - 线程安全操作
    """
    
    def __init__(self, max_size: int = 1000, ttl_seconds: int = 3600):
        self.max_size = max_size        # 最大缓存条目数
        self.ttl_seconds = ttl_seconds  # 缓存过期时间（秒）
        self._cache: OrderedDict = OrderedDict()  # 有序字典
        self._lock = threading.RLock()  # 可重入锁
```

**核心方法 - 获取缓存**：

```python
def get(self, key: str) -> Optional[Any]:
    """获取缓存值"""
    with self._lock:  # 加锁保证线程安全
        # 1. 检查键是否存在
        if key not in self._cache:
            return None

        entry = self._cache[key]

        # 2. 检查是否过期（TTL）
        if time.time() - entry['timestamp'] > self.ttl_seconds:
            del self._cache[key]  # 过期则删除
            return None

        # 3. 移动到末尾（标记为最近使用）
        self._cache.move_to_end(key)
        
        # 4. 返回缓存的值
        return entry['value']
```

**核心方法 - 设置缓存**：

```python
def set(self, key: str, value: Any) -> None:
    """设置缓存值"""
    with self._lock:
        # 1. 如果已存在，先删除（会在末尾重新添加）
        if key in self._cache:
            del self._cache[key]

        # 2. 添加新条目到末尾
        self._cache[key] = {
            'value': value,
            'timestamp': time.time()
        }

        # 3. 超出容量时，删除最旧的条目（开头位置）
        while len(self._cache) > self.max_size:
            self._cache.popitem(last=False)  # last=False 表示删除开头
```

**数据结构示意**：

```python
# _cache 内部结构
{
    "key1": {
        "value": 缓存的数据,
        "timestamp": 1714132800.123  # Unix 时间戳
    },
    "key2": {
        "value": 缓存的数据,
        "timestamp": 1714132900.456
    },
    ...
}

# OrderedDict 特点：
# - 保持插入顺序
# - popitem(last=False) 删除第一个元素
# - move_to_end(key) 将元素移到末尾
```

### 2.2 FileCache（文件缓存）

**特点**：

| 特性 | 说明 |
|------|------|
| 持久化 | 数据存储在磁盘，重启后仍有效 |
| 大容量 | 不受内存限制 |
| 适合场景 | 文档解析结果、大型数据 |

**类结构**：

```python
class FileCache:
    """
    文件系统缓存实现
    
    用于持久化缓存数据，适用于文档处理结果等大数据缓存。
    """
    
    def __init__(self, cache_dir: str = ".cache", ttl_seconds: int = 86400):
        self.cache_dir = Path(cache_dir)      # 缓存目录
        self.ttl_seconds = ttl_seconds        # 过期时间（默认24小时）
        self._lock = threading.Lock()         # 文件操作锁
        
        # 确保缓存目录存在
        self.cache_dir.mkdir(parents=True, exist_ok=True)
```

**文件存储结构**：

```
.cache/
└── documents/
    ├── a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6.json  ← 文件名是 key 的 MD5 值
    ├── b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7.json
    └── ...
```

**缓存文件内容**：

```json
{
  "value": "文档解析后的文本内容...",
  "timestamp": 1714132800.123,
  "key": "original_cache_key_name"
}
```

**核心方法**：

```python
def get(self, key: str) -> Optional[Any]:
    """获取缓存值"""
    file_path = self._get_file_path(key)  # 根据 key 计算文件路径
    
    with self._lock:
        if not file_path.exists():
            return None
        
        # 读取 JSON 文件
        with open(file_path, 'r', encoding='utf-8') as f:
            entry = json.load(f)
        
        # 检查过期
        if time.time() - entry['timestamp'] > self.ttl_seconds:
            file_path.unlink()  # 删除过期文件
            return None
        
        return entry['value']

def _get_file_path(self, key: str) -> Path:
    """将 key 转换为安全的文件名"""
    # 使用 MD5 哈希生成固定长度的文件名
    safe_key = hashlib.md5(key.encode()).hexdigest()
    return self.cache_dir / f"{safe_key}.json"
```

---

## 3. 四种全局缓存实例

### 3.1 缓存配置表

| 缓存名 | 类型 | 最大条目 | TTL | 存储位置 | 缓存内容 |
|--------|------|----------|-----|----------|----------|
| `query_cache` | LRUCache | 500 | 30分钟 | 内存 | 完整查询结果 |
| `vector_cache` | LRUCache | 1000 | 60分钟 | 内存 | 向量检索结果 |
| `embedding_cache` | LRUCache | 2000 | 2小时 | 内存 | 文本嵌入向量 |
| `document_cache` | FileCache | 无限 | 24小时 | 磁盘 | 文档解析结果 |

### 3.2 配置代码

```python
# backend/utils/cache.py

# 查询结果缓存（内存）
# 用户可能重复问相同问题，直接返回答案
query_cache = LRUCache(max_size=500, ttl_seconds=1800)    # 30分钟

# 向量检索缓存（内存）
# 相似问题的向量检索结果可复用
vector_cache = LRUCache(max_size=1000, ttl_seconds=3600)  # 60分钟

# 文档处理缓存（文件）
# 文档解析耗时，解析结果应持久化
document_cache = FileCache(cache_dir=".cache/documents", ttl_seconds=86400)  # 24小时

# 嵌入向量缓存（内存）
# Embedding API 有成本，同一文本不应重复计算
embedding_cache = LRUCache(max_size=2000, ttl_seconds=7200)  # 2小时
```

### 3.3 配置原因分析

**query_cache（500条，30分钟）**

```
原因分析：
├── 用户行为：用户可能在短时间内多次询问相同问题
├── 收益：命中后跳过整个 RAG 流程，节省 2-5 秒
├── 容量：500条可覆盖常见问题集合
└── TTL：30分钟后数据可能过时，需要重新查询
```

**vector_cache（1000条，60分钟）**

```
原因分析：
├── 使用场景：相似问题可能被多人多次提问
├── 收益：命中后跳过向量检索，节省 0.1-0.5 秒
├── 容量：1000条可覆盖常见查询模式
└── TTL：60分钟内文档库变化较小
```

**embedding_cache（2000条，2小时）**

```
原因分析：
├── 成本考虑：Embedding API 调用有费用
├── 收益：命中后跳过 API 调用，节省 0.5-1 秒 + 费用
├── 容量：2000条可覆盖常见文本片段
└── TTL：2小时内相同文本的嵌入向量不变
```

**document_cache（无限，24小时）**

```
原因分析：
├── 性能考虑：文档解析可能耗时数秒到数十秒
├── 收益：命中后跳过解析，直接使用缓存结果
├── 容量：磁盘空间充足，不过度限制
└── TTL：24小时后文档可能更新，需要重新解析
```

---

## 4. 核心算法解析

### 4.1 LRU 淘汰算法

**算法步骤**：

```
GET(key) 操作：
1. 查找 key 是否存在
   ├── 不存在 → 返回 None（缓存未命中）
   └── 存在 → 继续
   
2. 检查是否过期（当前时间 - 时间戳 > TTL）
   ├── 过期 → 删除条目，返回 None
   └── 未过期 → 继续
   
3. 将 key 移动到链表末尾（标记为最近使用）

4. 返回缓存的值

---

SET(key, value) 操作：
1. 如果 key 已存在 → 删除旧条目

2. 在链表末尾添加新条目
   {
       "value": value,
       "timestamp": 当前时间
   }

3. 检查链表长度是否超过 max_size
   └── 超过 → 删除链表开头的条目（最久未使用）
```

**时间复杂度**：

| 操作 | 时间复杂度 | 说明 |
|------|------------|------|
| GET | O(1) | OrderedDict 查找 + 移动都是 O(1) |
| SET | O(1) | OrderedDict 添加 + 删除都是 O(1) |

### 4.2 缓存键生成算法

```python
def _generate_key(self, *args, **kwargs) -> str:
    """生成唯一缓存键"""
    # 1. 将位置参数和关键字参数转换为字符串
    key_data = str(args) + str(sorted(kwargs.items()))
    
    # 2. 使用 MD5 哈希生成固定长度的键
    return hashlib.md5(key_data.encode()).hexdigest()
```

**示例**：

```python
# 输入参数
args = ("仟贝合盈兴邦",)
kwargs = {"limit": 5}

# 步骤 1：拼接字符串
key_data = "('仟贝合盈兴邦',){'limit': 5}"

# 步骤 2：MD5 哈希
key = "a1b2c3d4e5f67890a1b2c3d4e5f67890"  # 32位十六进制

# 为什么用 MD5？
# 1. 固定长度：无论输入多长，输出都是32字符
# 2. 避免非法字符：安全用于文件名
# 3. 唯一性：不同输入产生不同输出
```

### 4.3 TTL 过期检查

```python
def is_expired(entry: dict, current_time: float) -> bool:
    """检查缓存条目是否过期"""
    elapsed = current_time - entry['timestamp']
    return elapsed > self.ttl_seconds

# 示例
entry = {"value": "data", "timestamp": 1714132800.0}  # 缓存创建时间
current_time = 1714136400.0                           # 当前时间
ttl = 3600                                            # 60分钟

# 计算
elapsed = 1714136400.0 - 1714132800.0 = 3600秒
is_expired = (3600 > 3600) = False  # 刚好未过期
```

---

## 5. 缓存装饰器

### 5.1 同步装饰器

```python
def cached(cache: LRUCache, key_prefix: str = ""):
    """
    缓存装饰器工厂
    
    用法：
        @cached(query_cache, "query")
        def process_query(question: str):
            return expensive_operation(question)
    """
    def decorator(func: Callable):
        @wraps(func)  # 保留原函数的元信息
        def wrapper(*args, **kwargs):
            # 1. 生成缓存键
            key = f"{key_prefix}:{cache._generate_key(*args, **kwargs)}"

            # 2. 尝试从缓存获取
            result = cache.get(key)
            if result is not None:
                return result  # 缓存命中，直接返回

            # 3. 执行原函数
            result = func(*args, **kwargs)

            # 4. 存入缓存
            cache.set(key, result)

            return result
        return wrapper
    return decorator
```

**使用示例**：

```python
from backend.utils.cache import query_cache, cached

@cached(query_cache, "query")
def process_query(question: str) -> dict:
    """执行完整的 RAG 流程"""
    # 第一次调用：执行完整流程，结果被缓存
    # 第二次相同问题：直接返回缓存结果
    result = run_rag_pipeline(question)
    return result

# 效果等效于：
def process_query_with_cache(question: str) -> dict:
    cache_key = f"query:{question}"
    
    cached = query_cache.get(cache_key)
    if cached:
        return cached
    
    result = run_rag_pipeline(question)
    query_cache.set(cache_key, result)
    return result
```

### 5.2 异步装饰器

```python
def cached_async(cache: LRUCache, key_prefix: str = ""):
    """异步缓存装饰器"""
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            key = f"{key_prefix}:{cache._generate_key(*args, **kwargs)}"

            # 尝试从缓存获取
            result = cache.get(key)
            if result is not None:
                return result

            # 执行异步函数
            result = await func(*args, **kwargs)  # 注意 await

            # 存入缓存
            cache.set(key, result)

            return result
        return wrapper
    return decorator
```

**异步使用示例**：

```python
@cached_async(query_cache, "query")
async def process_query_async(question: str) -> dict:
    result = await run_rag_pipeline_async(question)
    return result
```

---

## 6. 实际应用场景

### 6.1 RetrieverAgent 检索缓存

```python
# backend/agents/retriever.py

def _semantic_search(self, question: str, limit: int) -> List[Dict]:
    """
    语义检索（带三级缓存）
    """
    # 第一级：向量检索结果缓存
    cache_key = f"semantic:{question}:{limit}"
    cached_result = vector_cache.get(cache_key)
    if cached_result is not None:
        print(f"[{self.name}] 向量检索缓存命中")
        return cached_result

    # 第二级：嵌入向量缓存
    embed_cache_key = f"embed:{question}"
    embedding = embedding_cache.get(embed_cache_key)
    
    if embedding is None:
        # 嵌入向量未缓存，调用 API
        print(f"[{self.name}] 调用 Embedding API")
        embedding = self.embedding_model.embed(question)
        embedding_cache.set(embed_cache_key, embedding)
    else:
        print(f"[{self.name}] 嵌入向量缓存命中")

    # 执行向量检索
    results = self.vector_store.search(embedding, limit)
    
    # 缓存检索结果
    vector_cache.set(cache_key, results)
    
    return results
```

**缓存命中流程图**：

```
问题: "仟贝合盈兴邦1号私募基金管理人"
          │
          ▼
┌─────────────────────────┐
│ 检查 vector_cache       │
│ key: "semantic:仟贝...:5" │
└─────────────────────────┘
          │
    命中？ ├─ 是 → 返回缓存结果 ──────────────┐
          │                                  │
          否                                 │
          ▼                                  │
┌─────────────────────────┐                  │
│ 检查 embedding_cache    │                  │
│ key: "embed:仟贝..."     │                  │
└─────────────────────────┘                  │
          │                                  │
    命中？ ├─ 是 → 使用缓存的向量              │
          │                                  │
          否                                 │
          ▼                                  │
┌─────────────────────────┐                  │
│ 调用 Embedding API      │                  │
│ 获取文本向量             │                  │
│ 存入 embedding_cache    │                  │
└─────────────────────────┘                  │
          │                                  │
          ▼                                  │
┌─────────────────────────┐                  │
│ 向量检索 VectorStore    │                  │
│ 存入 vector_cache       │                  │
└─────────────────────────┘                  │
          │                                  │
          ▼                                  │
       返回结果 ◄────────────────────────────┘
```

### 6.2 API 查询缓存

```python
# backend/api.py

@router.post("/query")
async def query_document(request: Request, question: str = Form(...)):
    """
    问答接口（带完整缓存）
    """
    # 生成缓存键
    cache_key = f"query:{question}"
    
    # 尝试从缓存获取完整结果
    cached_result = query_cache.get(cache_key)
    if cached_result is not None:
        # 缓存命中
        return JSONResponse(
            content=create_response(
                "success",
                "查询完成（来自缓存）",
                {
                    "answer": cached_result["answer"],
                    "sources": cached_result["sources"],
                    "cached": True
                }
            ),
            headers={"X-Cache-Status": "HIT"}  # 响应头标记缓存命中
        )

    # 缓存未命中，执行完整 RAG 流程
    result = run_rag_pipeline(question)

    # 缓存结果
    query_cache.set(cache_key, {
        "answer": result["answer"],
        "sources": result["sources"]
    })

    return JSONResponse(
        content=create_response("success", "查询完成", result),
        headers={"X-Cache-Status": "MISS"}  # 响应头标记缓存未命中
    )
```

### 6.3 文档处理缓存

```python
# backend/agents/document_parser.py

def process(self, file_path: str) -> List[Dict]:
    """
    处理文档（带文件缓存）
    """
    # 生成缓存键（基于文件路径和修改时间）
    file_stat = os.stat(file_path)
    cache_key = f"doc:{file_path}:{file_stat.st_mtime}"
    
    # 检查缓存
    cached = document_cache.get(cache_key)
    if cached:
        print(f"[DocumentParser] 缓存命中: {file_path}")
        return cached
    
    # 执行文档解析
    result = self._parse_file(file_path)
    
    # 缓存结果
    document_cache.set(cache_key, result)
    print(f"[DocumentParser] 已缓存: {file_path}")
    
    return result
```

---

## 7. 缓存管理 API

### 7.1 查看缓存统计

```http
GET /api/v1/cache/stats
```

**响应示例**：

```json
{
  "status": "success",
  "data": {
    "query_cache": {
      "size": 23,
      "max_size": 500,
      "ttl_seconds": 1800
    },
    "vector_cache": {
      "size": 156,
      "max_size": 1000,
      "ttl_seconds": 3600
    },
    "embedding_cache": {
      "size": 89,
      "max_size": 2000,
      "ttl_seconds": 7200
    }
  }
}
```

### 7.2 清空缓存

```http
POST /api/v1/cache/clear
Content-Type: application/x-www-form-urlencoded

cache_type=all
```

**参数说明**：

| 参数值 | 说明 |
|--------|------|
| `all` | 清空所有缓存 |
| `query` | 只清空查询缓存 |
| `vector` | 只清空向量缓存 |
| `embedding` | 只清空调入缓存 |
| `document` | 只清空文档缓存 |

**响应示例**：

```json
{
  "status": "success",
  "message": "缓存已清空",
  "data": {
    "cleared": ["query", "vector", "embedding", "document"]
  }
}
```

### 7.3 清理过期文档缓存

```http
POST /api/v1/cache/document/cleanup
```

**响应示例**：

```json
{
  "status": "success",
  "message": "文档缓存清理完成",
  "data": {
    "cleaned_count": 12
  }
}
```

---

## 8. 设计优势与最佳实践

### 8.1 设计优势

| 优势 | 说明 |
|------|------|
| **多层级** | 从查询结果到嵌入向量逐层缓存，精细控制 |
| **线程安全** | 使用锁保证并发安全，支持多请求 |
| **自动过期** | TTL 机制防止数据陈旧 |
| **容量控制** | LRU 淘汰策略防止内存溢出 |
| **持久化** | 文件缓存重启后仍有效 |
| **灵活配置** | 可根据负载调整缓存大小和 TTL |

### 8.2 性能收益分析

```
无缓存情况：
┌────────────┬────────────┬────────────┬────────────┐
│ 文档解析   │ Embedding  │ 向量检索   │ LLM生成    │
│   2-10s    │   0.5-1s   │  0.1-0.5s  │   1-3s     │
└────────────┴────────────┴────────────┴────────────┘
总耗时：约 3.6-14.5 秒

全命中情况：
┌────────────┐
│ 缓存命中   │
│   <0.01s  │
└────────────┘
总耗时：< 0.01 秒

性能提升：300-1000 倍
```

### 8.3 最佳实践

**1. 合理设置 TTL**

```python
# 数据变化频繁的，设置较短 TTL
query_cache = LRUCache(ttl_seconds=1800)    # 30分钟

# 数据稳定的，设置较长 TTL
embedding_cache = LRUCache(ttl_seconds=7200)  # 2小时
```

**2. 合理设置容量**

```python
# 热点数据量小，可设置较小容量
query_cache = LRUCache(max_size=500)

# 数据类型多样，设置较大容量
embedding_cache = LRUCache(max_size=2000)
```

**3. 缓存键设计**

```python
# 好：包含关键参数
key = f"query:{question}:{top_k}"

# 不好：缺少参数，可能缓存错误结果
key = f"query:{question}"
```

**4. 监控缓存命中率**

```python
class LRUCache:
    def __init__(self, ...):
        self.hits = 0
        self.misses = 0
    
    def get(self, key):
        if key in self._cache:
            self.hits += 1
            ...
        else:
            self.misses += 1
        ...
    
    def get_hit_rate(self):
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0
```

### 8.4 注意事项

| 问题 | 解决方案 |
|------|----------|
| 内存占用过高 | 减小 max_size |
| 数据不一致 | 缩短 TTL 或手动清理 |
| 缓存穿透 | 对空结果也进行缓存 |
| 缓存雪崩 | TTL 添加随机偏移 |

---

## 附录：相关文件

| 文件 | 说明 |
|------|------|
| `backend/utils/cache.py` | 缓存实现 |
| `backend/agents/retriever.py` | 检索缓存使用 |
| `backend/api.py` | API 缓存接口 |
| `.cache/documents/` | 文档缓存目录 |

---

> **报告生成时间**: 2026-04-26
