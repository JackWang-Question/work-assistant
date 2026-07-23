# DocumentRecognizer 文档识别失败问题排查报告

**报告日期**: 2026-05-03  
**问题现象**: 用户查询"聚鸣匠传12号与图灵笛卡尔多空三号哪个风险等级高"时，无法正确识别并过滤到指定文档

---

## 一、问题现象

### 1.1 用户查询
```
问题: 聚鸣匠传12号与图灵笛卡尔多空三号哪个风险等级高
```

### 1.2 预期行为
- DocumentRecognizer 应识别出两个文档：
  - 聚鸣匠传12号私募证券投资基金基金合同.pdf
  - 图灵笛卡尔多空三号私募证券投资基金基金合同.pdf
- 检索时应使用 `$or` 过滤条件仅在这两个文档中搜索

### 1.3 实际行为
- DocumentRecognizer 未识别到任何文档
- 检索返回了无关的"恒天千象二期"文档内容

---

## 二、排查过程

### 2.1 检查已上传文档

```bash
$ ls -la uploads/
a6609762-bc56-4a4d-b51c-9814b12108a7.pdf
ad1a5c93-6aea-487d-bb85-1b5071ae8b2a.pdf
d21a2afb-1537-404c-b926-59d1bc554bd0.pdf
```

**发现**: 上传的文件名是 UUID 格式（如 `ad1a5c93-6aea-487d-bb85-1b5071ae8b2a.pdf`）

### 2.2 检查元数据映射

```json
{
  "ad1a5c93-6aea-487d-bb85-1b5071ae8b2a.pdf": {
    "original_name": "图灵笛卡尔多空三号私募证券投资基金基金合同.pdf"
  },
  "d21a2afb-1537-404c-b926-59d1bc554bd0.pdf": {
    "original_name": "聚鸣匠传12号私募证券投资基金基金合同.pdf"
  }
}
```

**发现**: 元数据中有 UUID 到原始文件名的映射

### 2.3 检查向量库 source 字段

```python
# 向量库中的 source 字段:
sources = ['ad1a5c93-6aea-487d-bb85-1b5071ae8b2a.pdf']  # UUID 格式
```

**发现关键词**: 向量库中的 `source` 字段存的是 UUID 文件名，而不是原始文件名！

### 2.4 检查 DocumentRecognizer 同步的文档名

```python
# DocumentRecognizer 同步的文档名:
['a6609762-bc56-4a4d-b51c-9814b12108a7.pdf', ...]  # UUID 格式

# 生成的别名:
'a6609762-bc56-4a4d-b51c-9814b12108a7.pdf': ['a6609762-bc56-4a4d-b51c-9814b12108a7']
```

**发现**: DocumentRecognizer 从 uploads 目录同步文件名，得到的是 UUID 格式，无法与用户问题中的"聚鸣匠传12号"匹配

---

## 三、根因分析

### 3.1 数据流追踪

| 阶段 | 文件名格式 | 问题 |
|------|------------|------|
| 上传保存 | UUID（如 `d21a2afb-1537-404c-b926-59d1bc554bd0.pdf`） | ✅ 正常（避免文件名冲突） |
| 元数据存储 | UUID → 原始文件名映射 | ✅ 正常 |
| 文档解析 source | UUID（从文件路径提取） | ❌ **应该用原始文件名** |
| 向量库 source | UUID | ❌ **无法匹配用户输入** |
| BM25 索引 source | UUID | ❌ **无法匹配用户输入** |
| DocumentRecognizer | UUID（从 uploads 目录同步） | ❌ **无法识别原始文件名** |

### 3.2 核心问题

**问题1**: 文档解析时 `source` 字段使用了存储文件名（UUID），而非原始文件名

```python
# document_parser.py 第37行
file_name = Path(file_path).name  # 得到 UUID 格式
```

**问题2**: DocumentRecognizer 从 uploads 目录同步文件名，而非从元数据获取原始文件名

```python
# retriever.py update_document_index()
for file_path in Path(UPLOADS_DIR).glob("*"):
    document_names.append(file_path.name)  # 得到 UUID 格式
```

**问题3**: 别名生成正则只匹配阿拉伯数字，不匹配中文数字

```python
# 原正则只匹配: 12号、1期
# 不匹配: 三号、二期
patterns = [r'([^\d\n]+?\d+号)']  # 只匹配阿拉伯数字
```

---

## 四、解决方案

### 4.1 修改文档解析器（传入原始文件名）

**文件**: `backend/agents/document_parser.py`

```python
# 修改前
def process(self, file_path: str) -> List[Dict[str, Any]]:
    file_name = Path(file_path).name  # UUID 格式

# 修改后
def process(self, file_path: str, original_name: str = None) -> List[Dict[str, Any]]:
    file_name = original_name if original_name else Path(file_path).name
```

### 4.2 修改上传接口（传入原始文件名）

**文件**: `backend/api.py`

```python
# 修改前
parsed_data = document_parser.process(file_path)

# 修改后
parsed_data = document_parser.process(file_path, original_name=file.filename)
```

### 4.3 修改 DocumentRecognizer（从元数据同步）

**文件**: `backend/agents/document_recognizer.py`

新增方法：
```python
def update_from_metadata(self):
    """从元数据同步文档名称（使用原始文件名）"""
    from backend.utils.document_meta import document_meta_manager
    
    metadata = document_meta_manager.get_all_documents()
    original_names = []
    self._stored_to_original = {}
    
    for stored_name, info in metadata.items():
        original_name = info.get("original_name", stored_name)
        original_names.append(original_name)
        self._stored_to_original[stored_name] = original_name
    
    self.update_documents(original_names, self._stored_to_original)
```

### 4.4 修改 RetrieverAgent（使用元数据同步）

**文件**: `backend/agents/retriever.py`

```python
def update_document_index(self, document_names: list = None):
    # 从元数据同步原始文件名
    self.document_recognizer.update_from_metadata()
```

### 4.5 修复别名生成正则（支持中文数字）

**文件**: `backend/agents/document_recognizer.py`

```python
# 修改前
patterns = [
    r'([^\d\n]+?\d+号)',  # 只匹配阿拉伯数字
]

# 修改后
patterns = [
    r'([^\d\n一二三四五六七八九十]+?\d+号)',          # 阿拉伯数字: 12号
    r'([^\d\n一二三四五六七八九十]+?[一二三四五六七八九十]+号)',  # 中文数字: 三号
]
```

### 4.6 创建数据迁移脚本

**文件**: `scripts/migrate_source_field.py`

将现有向量库中的 UUID 格式 source 字段更新为原始文件名。

---

## 五、验证结果

### 5.1 迁移前

```
问题: 聚鸣匠传12号与图灵笛卡尔多空三号哪个风险等级高
识别结果: []
过滤条件: None
```

### 5.2 迁移后

```
问题: 聚鸣匠传12号与图灵笛卡尔多空三号哪个风险等级高
识别结果: ['图灵笛卡尔多空三号私募证券投资基金基金合同.pdf', '聚鸣匠传12号私募证券投资基金基金合同.pdf']
匹配详情: {'图灵笛卡尔多空三号私募证券投资基金基金合同.pdf': '图灵笛卡尔多空三号', '聚鸣匠传12号私募证券投资基金基金合同.pdf': '聚鸣匠传12号'}
过滤条件: {'$or': [{'source': '图灵笛卡尔多空三号私募证券投资基金基金合同.pdf'}, {'source': '聚鸣匠传12号私募证券投资基金基金合同.pdf'}]}
```

### 5.3 数据迁移结果

```
向量库 source 字段迁移工具
找到 3 个文档映射
需要更新 101 条记录
迁移完成！更新了 101 条记录
验证结果:
  [1] source: 图灵笛卡尔多空三号私募证券投资基金基金合同.pdf
  [2] source: 图灵笛卡尔多空三号私募证券投资基金基金合同.pdf
  ...
```

---

## 六、修改文件清单

| 文件 | 操作 | 改动说明 |
|------|------|----------|
| `backend/agents/document_parser.py` | 修改 | 添加 `original_name` 参数 |
| `backend/api.py` | 修改 | 上传时传入原始文件名 |
| `backend/agents/document_recognizer.py` | 修改 | 添加 `update_from_metadata()`，修复中文数字正则 |
| `backend/agents/retriever.py` | 修改 | 使用元数据同步文档名 |
| `scripts/migrate_source_field.py` | 新建 | 数据迁移脚本 |

---

## 七、后续建议

### 7.1 需要重新上传文档

向量库已迁移成功，但 BM25 索引仍是旧数据。建议：
- **方案A**: 重新上传所有文档（推荐）
- **方案B**: 运行迁移脚本后重启服务

### 7.2 代码改进建议

1. **统一 source 字段格式**: 建议在知识库构建时统一使用原始文件名
2. **增强别名匹配**: 考虑支持更多命名模式（如"第X期"、"(X)期"等）
3. **添加单元测试**: 为 DocumentRecognizer 添加测试用例覆盖各种文件名格式

---

## 八、附录：验证命令

```bash
# 检查向量库 source 字段
cd D:/study/work-assistant && python -c "
from backend.utils.vector_store import VectorStore
vs = VectorStore()
results = vs.collection.get(limit=5, include=['metadatas'])
for m in results['metadatas']:
    print(f\"source: {m.get('source')}\")
"

# 测试文档识别
cd D:/study/work-assistant && python -c "
from backend.agents.document_recognizer import get_document_recognizer
from backend.agents.retriever import RetrieverAgent
recognizer = get_document_recognizer()
RetrieverAgent().update_document_index()
matched, details = recognizer.recognize('聚鸣匠传12号与图灵笛卡尔多空三号哪个风险等级高')
print(f'识别结果: {matched}')
"

# 运行数据迁移
python scripts/migrate_source_field.py
```

---

*报告完成*
