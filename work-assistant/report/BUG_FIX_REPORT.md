# 办公智能助手 - 问题修复报告

> 本报告记录了项目从"无法返回答案"到"正常工作"的完整修复过程，适合初学者学习调试方法。

---

## 目录

1. [问题现象](#1-问题现象)
2. [问题诊断过程](#2-问题诊断过程)
3. [修复方案详解](#3-修复方案详解)
4. [学到的经验](#4-学到的经验)
5. [附录：修改的文件清单](#5-附录修改的文件清单)

---

## 1. 问题现象

### 1.1 用户报告

用户上传文档后，提问"仟贝合盈兴邦 1 号私募证券投资基金的管理人是谁"，系统返回：

```json
{
  "answer": "抱歉，未找到相关的文档内容来回答您的问题。",
  "sources": []
}
```

### 1.2 初步观察

- 文档上传接口返回成功
- 查询接口返回成功，但答案为空
- `sources` 字段为空数组，说明检索没有找到相关内容

---

## 2. 问题诊断过程

### 2.1 诊断方法：日志分析

**第一步：查看系统日志**

```bash
# 查看应用日志
cat logs/app.log
```

发现早期有错误记录：
```
error_type: "upload_error"
error_message: "name 'os' is not defined"
```

这是旧错误，代码已修复，但提示我们需要查看当前状态。

### 2.2 诊断方法：缓存和指标检查

**第二步：检查缓存状态**

```bash
curl http://localhost:8000/api/v1/cache/stats
```

返回：
```json
{
  "query_cache": {"size": 1},
  "vector_cache": {"size": 2},
  "embedding_cache": {"size": 1}
}
```

缓存有数据，说明请求被处理过。

**第三步：检查错误案例**

```bash
curl http://localhost:8000/api/v1/bad-cases
```

发现有历史错误记录。

### 2.3 诊断方法：数据存储检查

**第四步：检查数据存储目录**

```bash
ls -la uploads/ chroma_db/ .cache/
```

发现：
- `uploads/` 目录为空（可能上传失败）
- `chroma_db/` 目录不存在（向量数据库未创建）

### 2.4 问题定位总结

通过以上诊断，发现问题链条：

```
问题1: document_parser.py 返回的是硬编码示例数据
    ↓
问题2: knowledge_builder.py 没有真正存储向量
    ↓
问题3: VectorStore 和 BM25Index 实例不共享
    ↓
问题4: 相关性判断对中文分词有问题
    ↓
问题5: DeepSeek API 配置使用旧版 SDK
```

---

## 3. 修复方案详解

### 3.1 修复问题1：文档解析器返回假数据

**文件**: `backend/agents/document_parser.py`

**问题描述**：
原代码直接返回硬编码的示例数据，不解析真实文件内容：

```python
# 原代码（错误）
def process(self, file_path: str):
    sample_data = [
        {"text": "这是第一段文本内容", ...},  # 假数据！
        {"text": "这是第二段文本内容", ...},
    ]
    return sample_data
```

**修复方案**：
实现真正的文档解析逻辑，支持 PDF、Word、TXT、图片等格式：

```python
# 修复后的代码
def process(self, file_path: str):
    # 检查文件是否存在
    if not os.path.exists(file_path):
        return []
    
    # 根据文件类型选择解析方法
    file_ext = Path(file_path).suffix.lower()
    
    if file_ext == '.pdf':
        return self._parse_pdf(file_path)
    elif file_ext in ['.doc', '.docx']:
        return self._parse_word(file_path)
    elif file_ext == '.txt':
        return self._parse_txt(file_path)
    # ... 其他格式

def _parse_txt(self, file_path: str):
    """解析 TXT 文件"""
    # 尝试多种编码
    encodings = ['utf-8', 'gbk', 'gb2312']
    for encoding in encodings:
        try:
            with open(file_path, 'r', encoding=encoding) as f:
                text = f.read()
            # 按段落分割
            paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
            return [{"text": p, "type": "text", "page": 1} for p in paragraphs]
        except UnicodeDecodeError:
            continue
    return []
```

**知识点**：
- 文件解析需要处理多种编码（UTF-8, GBK 等）
- 需要按段落分割文本，而不是整块处理
- 不同文件格式需要不同的解析策略

---

### 3.2 修复问题2：向量数据库未持久化

**文件**: `backend/utils/vector_store.py`

**问题描述**：
使用 `chromadb.Client` 而非 `PersistentClient`，数据不落盘：

```python
# 原代码（错误）
from chromadb import Client
from chromadb.config import Settings

self.client = Client(Settings(persist_directory=persist_directory))
```

**修复方案**：
使用 `PersistentClient` 确保数据持久化：

```python
# 修复后的代码
from chromadb import PersistentClient

# 使用 PersistentClient 确保数据持久化
self.client = PersistentClient(path=persist_directory)
```

**同时解决实例共享问题**：

```python
class VectorStore:
    # 类级别共享实例，确保所有组件使用同一个数据库
    _shared_client = None
    _shared_collection = None

    def __init__(self, persist_directory: str = "chroma_db"):
        if VectorStore._shared_client is None:
            VectorStore._shared_client = PersistentClient(path=persist_directory)
        
        self.client = VectorStore._shared_client
        self.collection = VectorStore._shared_collection
```

**知识点**：
- `PersistentClient` 会将数据写入磁盘
- 类级别变量（`_shared_client`）实现单例模式，避免重复连接
- 多个 Agent 需要共享同一个数据库连接

---

### 3.3 修复问题3：BM25 索引实例不共享

**文件**: `backend/utils/bm25_index.py`

**问题描述**：
`RetrieverAgent` 和 `KnowledgeBuilderAgent` 各自创建 BM25Index 实例，导致：
- 一个写入索引，另一个读取空索引

**修复方案**：
使用类级别共享变量：

```python
class BM25Index:
    # 类级别共享实例
    _shared_bm25 = None
    _shared_documents = []
    
    def __init__(self, index_file: str = "bm25_index.pkl"):
        # 使用共享实例
        self.bm25 = BM25Index._shared_bm25
        self.documents = BM25Index._shared_documents
        
        if BM25Index._shared_bm25 is None:
            self.load_index()
    
    def build_index(self, documents):
        self.documents = documents
        BM25Index._shared_documents = documents  # 更新共享实例
        # ... 构建索引
        BM25Index._shared_bm25 = self.bm25  # 更新共享实例
```

**知识点**：
- Python 类变量是所有实例共享的
- 通过 `ClassName.variable` 访问类变量
- 更新共享数据时需要同时更新类变量

---

### 3.4 修复问题4：中文分词问题

**文件**: `backend/agents/relevance_judge.py`

**问题描述**：
原代码使用空格分词，对中文无效：

```python
# 原代码（错误）
keywords = question_lower.split()  # 中文不会被分割
for keyword in keywords:
    if keyword in text_lower:
        score += 0.2
```

**修复方案**：
实现简单的中英文分词：

```python
def _extract_keywords(self, text: str) -> List[str]:
    """提取关键词（支持中英文）"""
    keywords = []
    for word in text.split():
        if word.isascii():
            # 英文单词
            keywords.append(word.lower())
        else:
            # 中文按字符分割
            keywords.extend(list(word))
    return keywords

def _calculate_relevance_score(self, question: str, candidate: Dict) -> float:
    question_keywords = self._extract_keywords(question)
    text_lower = candidate.get("text", "").lower()
    
    score = 0.0
    for keyword in question_keywords:
        if keyword in text_lower:
            score += 0.15
    return min(score, 1.0)
```

**知识点**：
- `str.isascii()` 判断是否为 ASCII 字符（英文）
- 中文需要按字符分割：`list("中文")` → `['中', '文']`
- 实际项目可以使用专业分词库（如 jieba）

---

### 3.5 修复问题5：DeepSeek API 配置

**文件**: `backend/models/plugins.py`

**问题描述**：
使用旧版 OpenAI SDK 语法，且 openai 库未安装：

```python
# 原代码（错误）
import openai
self.openai.api_key = api_key
self.openai.base_url = "https://api.deepseek.com/v1"

response = self.openai.ChatCompletion.create(...)  # 旧版语法
```

**修复方案**：
使用新版 OpenAI SDK 语法：

```python
# 修复后的代码
from openai import OpenAI

self.client = OpenAI(
    api_key=api_key,
    base_url="https://api.deepseek.com/v1"
)

response = self.client.chat.completions.create(
    model=self.model_name,
    messages=[{"role": "user", "content": prompt}],
    max_tokens=max_tokens
)
return response.choices[0].message.content
```

**安装依赖**：
```bash
pip install openai
```

**知识点**：
- OpenAI SDK 1.0+ 版本语法变化很大
- 新版使用 `client.chat.completions.create()` 而非 `ChatCompletion.create()`
- DeepSeek API 兼容 OpenAI SDK，只需修改 `base_url`

---

### 3.6 修复问题6：Embedding API 调用

**文件**: `backend/models/plugins.py`

**问题描述**：
`QwenEmbeddingModel` 只返回占位向量，未真正调用 API：

```python
# 原代码（错误）
def embed(self, text: str):
    print(f"使用千问嵌入模型处理...")
    return [0.1] * 384  # 假向量！
```

**修复方案**：
使用 httpx 调用 SiliconFlow 的 Embedding API：

```python
def embed(self, text: str) -> List[float]:
    with self.httpx.Client(timeout=30.0) as client:
        response = client.post(
            f"{self.api_base}/embeddings",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": self.model_name,
                "input": text,
                "encoding_format": "float"
            }
        )
        result = response.json()
        return result["data"][0]["embedding"]
```

**知识点**：
- Embedding API 返回向量维度通常为 1024 或 768
- 需要设置合理的超时时间
- API 密钥通过 Header 传递

---

### 3.7 修复问题7：knowledge_builder 未使用 API embedding

**文件**: `backend/agents/knowledge_builder.py`

**问题描述**：
`KnowledgeBuilderAgent` 只使用本地模型，没有 API embedding 支持。

**修复方案**：
添加 `set_embedding_model` 方法：

```python
def set_embedding_model(self, model_name: str, config: Dict[str, Any] = None):
    """设置 API 方式的 embedding 模型"""
    from backend.models.plugins import QwenEmbeddingModel
    self.api_embedding_model = QwenEmbeddingModel(
        api_key=config.get("api_key"),
        model_name=config.get("model_name"),
        api_base=config.get("api_base")
    )

def _get_embedding(self, text: str) -> List[float]:
    # 优先使用 API embedding
    if self.api_embedding_model is not None:
        return self.api_embedding_model.embed(text)
    # 备用：本地模型
    if self.model is not None:
        return self.model.encode(text).tolist()
    # 最后：占位向量
    return [0.0] * 1024
```

**在 main.py 中配置**：

```python
# 添加知识库构建器的 embedding 配置
knowledge_builder.set_embedding_model("qwen-embedding", {
    "api_key": os.getenv("SILICONFLOW_API_KEY"),
    "model_name": os.getenv("EMBEDDING_MODEL"),
    "api_base": os.getenv("SILICONFLOW_API_BASE")
})
```

---

## 4. 学到的经验

### 4.1 调试技巧

| 技巧 | 说明 |
|------|------|
| 查看日志 | `logs/app.log` 记录所有操作 |
| 检查缓存状态 | `/api/v1/cache/stats` 查看缓存命中情况 |
| 检查错误案例 | `/api/v1/bad-cases` 查看历史错误 |
| 检查数据存储 | 查看 `chroma_db/`、`uploads/` 目录 |
| 添加打印语句 | 关键位置添加 `print()` 输出中间结果 |

### 4.2 架构设计原则

1. **单例模式**：数据库连接应该全局共享
2. **依赖注入**：通过 `set_xxx_model` 方法注入依赖
3. **降级策略**：API 失败时有备用方案
4. **日志记录**：关键操作都要记录日志

### 4.3 常见陷阱

| 陷阱 | 表现 | 解决方法 |
|------|------|----------|
| 类实例不共享 | 写入的数据读不到 | 使用类变量共享 |
| 编码问题 | 中文乱码 | 尝试多种编码 |
| API 版本不兼容 | 调用报错 | 查看最新文档 |
| 异步/同步混用 | 数据未写入就返回 | 使用 `await` 或回调 |

### 4.4 RAG 系统调试流程

```
1. 检查文档是否正确解析
   ↓
2. 检查向量是否正确存储
   ↓
3. 检查检索是否返回结果
   ↓
4. 检查相关性过滤是否过于严格
   ↓
5. 检查 LLM 是否正确生成答案
```

---

## 5. 附录：修改的文件清单

| 文件 | 修改内容 |
|------|----------|
| `backend/agents/document_parser.py` | 实现真正的文档解析逻辑 |
| `backend/agents/knowledge_builder.py` | 添加 API embedding 支持 |
| `backend/utils/vector_store.py` | 使用 PersistentClient + 单例模式 |
| `backend/utils/bm25_index.py` | 单例模式 + 中文分词支持 |
| `backend/agents/relevance_judge.py` | 中文分词支持 |
| `backend/agents/retriever.py` | 添加调试日志 |
| `backend/models/plugins.py` | 修复 DeepSeek 和 Qwen API 调用 |
| `backend/main.py` | 添加 knowledge_builder 的 embedding 配置 |
| `start.bat` | 添加 `--server.headless true` 参数 |
| `requirements.txt` | 确认 openai 依赖 |

---

## 6. 验证结果

修复后，系统正常工作：

```bash
# 上传文档
curl -X POST "http://localhost:8000/api/v1/upload" -F "file=@test.txt"
# 返回: {"status": "success", "vector_count": 1, "bm25_docs": 1}

# 查询问题
curl -X POST "http://localhost:8000/api/v1/query" -d "question=管理人是？"
# 返回: {"answer": "根据文档内容，管理人是仟贝投资管理有限公司。", "sources": [...]}
```

---

> **报告生成时间**: 2026-04-26
> 
> **修复人**: Claude Code AI Assistant
