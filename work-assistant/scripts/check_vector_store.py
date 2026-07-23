"""检查向量库数据分布"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.utils.vector_store import VectorStore
from backend.utils.bm25_index import BM25Index

print("=" * 50)
print("向量库分布检查")
print("=" * 50)

# 检查向量库
vs = VectorStore()
records = vs.collection.get(include=['metadatas'])

sources = {}
for m in records['metadatas']:
    s = m.get('source', 'unknown')
    sources[s] = sources.get(s, 0) + 1

print(f"\n向量库总数: {len(records['metadatas'])} 条")
print("\n各文档分布:")
for s, c in sorted(sources.items()):
    print(f"  {s}: {c} 条")

# 检查 BM25
bm25 = BM25Index()
print(f"\nBM25 索引总数: {len(bm25.documents)} 条")

if bm25.documents:
    bm25_sources = {}
    for doc in bm25.documents:
        s = doc.get('metadata', {}).get('source', 'unknown')
        bm25_sources[s] = bm25_sources.get(s, 0) + 1
    print("\nBM25 各文档分布:")
    for s, c in sorted(bm25_sources.items()):
        print(f"  {s}: {c} 条")
