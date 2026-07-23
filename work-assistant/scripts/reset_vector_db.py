"""
重置向量数据库脚本

用途：清空向量数据库，用于重新导入文档
运行：python scripts/reset_vector_db.py
"""

import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.utils.vector_store import VectorStore
from backend.config.paths import CHROMA_DB_PATH
from chromadb import PersistentClient


def reset_vector_database():
    """重置向量数据库"""
    vs = VectorStore()
    count = vs.collection.count()
    print(f"当前文档数: {count}")

    if count == 0:
        print("数据库已为空，无需清理")
        return

    # 删除集合并重新创建
    vs.delete_collection()
    print("向量数据库已清空")

    # 重新创建空集合
    client = PersistentClient(path=str(CHROMA_DB_PATH))
    client.get_or_create_collection(
        'document_chunks',
        metadata={'hnsw:space': 'cosine'}
    )
    print("已重新创建空集合，请重新上传文档")


if __name__ == "__main__":
    reset_vector_database()
