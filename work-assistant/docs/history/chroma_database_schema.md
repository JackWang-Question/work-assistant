# Chroma 向量数据库表结构说明文档

**数据库类型**: SQLite  
**数据库路径**: `D:\study\work-assistant\db\chroma_db\chroma.sqlite3`  
**文档生成日期**: 2026-05-03  
**Chroma 版本**: 0.4.x+

---

## 一、数据库概览

Chroma 使用 SQLite 作为元数据和索引的存储后端，向量数据本身存储在单独的目录中。

### 当前数据统计

| 指标 | 数值 |
|------|------|
| 集合数 (collections) | 1 |
| 向量数 (embeddings) | 101 |
| 元数据记录数 | 404 |
| 向量维度 | 2560 |
| 集合名称 | document_chunks |

---

## 二、核心表结构

### 2.1 collections（集合表）

存储向量集合的元信息。

| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT | 集合唯一标识（UUID） |
| name | TEXT | 集合名称，如 `document_chunks` |
| dimension | INTEGER | 向量维度，如 2560 |
| database_id | TEXT | 所属数据库ID |
| config_json_str | TEXT | 配置信息（JSON格式） |
| schema_str | TEXT | 集合的Schema定义 |

**当前数据样例**:
```
id: 3c44e202-b486-4c04-88cb-9fa863a7d8bd
name: document_chunks
dimension: 2560
database_id: 00000000-0000-0000-0000-000000000000
config: {}
```

---

### 2.2 embeddings（向量索引表）

存储向量记录的索引信息（不含向量数据本身）。

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER | 自增主键 |
| segment_id | TEXT | 所属分段ID |
| embedding_id | TEXT | 向量标识（如 `chunk_0`, `chunk_1`） |
| seq_id | BLOB | 序列ID（用于版本控制） |
| created_at | TIMESTAMP | 创建时间 |

**数据样例**:
```
id: 102, segment_id: 42c8f9d1..., embedding_id: chunk_0
id: 103, segment_id: 42c8f9d1..., embedding_id: chunk_1
```

---

### 2.3 embedding_metadata（向量元数据表）

存储每个向量的元数据（如来源、页码等）。

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER | 关联 embeddings.id |
| key | TEXT | 元数据键名 |
| string_value | TEXT | 字符串值 |
| int_value | INTEGER | 整数值 |
| float_value | REAL | 浮点数值 |
| bool_value | INTEGER | 布尔值（0/1） |

**当前使用的元数据字段**:

| Key | 类型 | 说明 |
|-----|------|------|
| source | string | 文档来源（文件名） |
| page | int | 页码 |
| type | string | 切片类型（text） |
| chroma:document | string | 文档文本内容 |

**数据样例**:
```sql
id: 102, key: source, string: '图灵笛卡尔多空三号私募证券投资基金基金合同.pdf'
id: 102, key: page, int: 1
id: 102, key: type, string: 'text'
id: 102, key: 'chroma:document', string: '图灵笛卡尔多空三号私募...'
```

---

### 2.4 segments（分段表）

存储集合的分段信息（用于数据分片）。

| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT | 分段唯一标识 |
| type | TEXT | 分段类型 |
| scope | TEXT | 分段作用域 |
| collection | TEXT | 所属集合ID |

---

### 2.5 collection_metadata（集合元数据表）

存储集合级别的元数据。

| 字段 | 类型 | 说明 |
|------|------|------|
| collection_id | TEXT | 关联 collections.id |
| key | TEXT | 元数据键 |
| str_value | TEXT | 字符串值 |
| int_value | INTEGER | 整数值 |
| float_value | REAL | 浮点数值 |
| bool_value | INTEGER | 布尔值 |

---

## 三、系统管理表

### 3.1 migrations（迁移记录表）

记录数据库Schema的迁移历史。

| 字段 | 类型 | 说明 |
|------|------|------|
| dir | TEXT | 迁移目录 |
| version | INTEGER | 版本号 |
| filename | TEXT | 迁移文件名 |
| sql | TEXT | 执行的SQL |
| hash | TEXT | 内容哈希 |

**当前记录数**: 18（表示已执行18次迁移）

---

### 3.2 tenants（租户表）

多租户支持。

| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT | 租户唯一标识 |

---

### 3.3 databases（数据库表）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT | 数据库唯一标识 |
| name | TEXT | 数据库名称 |
| tenant_id | TEXT | 所属租户 |

---

### 3.4 acquire_write（写锁表）

并发写入控制。

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER | 锁记录ID |
| lock_status | INTEGER | 锁状态 |

---

### 3.5 maintenance_log（维护日志表）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER | 日志ID |
| timestamp | INTEGER | 时间戳 |
| operation | TEXT | 操作类型 |

---

## 四、全文搜索表（FTS）

Chroma 使用 SQLite FTS5 实现全文搜索功能。

### 4.1 embedding_fulltext_search

全文搜索主表。

### 4.2 embedding_fulltext_search_data

存储被索引的数据块。

### 4.3 embedding_fulltext_search_idx

倒排索引表。

### 4.4 embedding_fulltext_search_content

索引内容表。

### 4.5 embedding_fulltext_search_docsize

文档大小记录。

### 4.6 embedding_fulltext_search_config

FTS配置表。

---

## 五、队列相关表

### 5.1 embeddings_queue（向量队列表）

存储待处理的向量操作。

| 字段 | 类型 | 说明 |
|------|------|------|
| seq_id | INTEGER | 序列号 |
| created_at | TIMESTAMP | 创建时间 |
| operation | INTEGER | 操作类型 |
| topic | TEXT | 主题 |
| id | TEXT | 向量ID |
| vector | BLOB | 向量数据（二进制） |
| encoding | TEXT | 编码方式 |
| metadata | TEXT | 元数据（JSON） |

---

### 5.2 embeddings_queue_config（队列配置表）

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER | 配置ID |
| config_json_str | TEXT | 配置（JSON格式） |

---

## 六、表关系图

```
┌─────────────┐     ┌─────────────┐     ┌──────────────────┐
│  databases  │────→│ collections │────→│ collection_metadata│
└─────────────┘     └─────────────┘     └──────────────────┘
                           │
                           ▼
                    ┌─────────────┐
                    │   segments  │
                    └─────────────┘
                           │
                           ▼
                    ┌─────────────┐     ┌──────────────────┐
                    │  embeddings │────→│ embedding_metadata│
                    └─────────────┘     └──────────────────┘
                           │
                           ▼
              ┌─────────────────────────┐
              │ embedding_fulltext_search │ (FTS)
              └─────────────────────────┘
```

---

## 七、常用查询示例

### 7.1 查看所有集合

```sql
SELECT id, name, dimension FROM collections;
```

### 7.2 统计向量数量

```sql
SELECT COUNT(*) FROM embeddings;
```

### 7.3 查看某个集合的所有元数据

```sql
SELECT e.embedding_id, m.key, m.string_value, m.int_value
FROM embeddings e
JOIN embedding_metadata m ON e.id = m.id
WHERE m.key = 'source'
LIMIT 10;
```

### 7.4 查看文档来源统计

```sql
SELECT string_value, COUNT(*) as count
FROM embedding_metadata
WHERE key = 'source'
GROUP BY string_value;
```

---

## 八、数据文件结构

向量数据实际存储在独立目录中：

```
db/chroma_db/
├── chroma.sqlite3                      # SQLite 数据库文件
└── 326d6428-d08d-44a4-9d7f-1930121aca19/  # 向量数据目录
    └── (HNSW索引文件)
```

---

## 九、注意事项

1. **不要直接修改数据库**: Chroma 通过 API 操作，直接修改数据库可能导致数据不一致
2. **向量维度固定**: 创建集合后向量维度不可更改
3. **元数据类型**: 单个key只能存储一种类型的值（string/int/float/bool）
4. **全文搜索**: 自动为 `chroma:document` 字段创建全文索引

---

*文档完成*
