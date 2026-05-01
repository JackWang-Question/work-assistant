from chromadb import PersistentClient
import numpy as np
from typing import List, Dict, Any
import os
from pathlib import Path


def _get_default_persist_directory():
    """获取默认的向量数据库路径"""
    from backend.config.paths import CHROMA_DB_PATH
    return str(CHROMA_DB_PATH)


class VectorStore:
    """向量存储管理类
    用于管理向量数据库中的文档嵌入和检索功能"""

    # 类级别的共享实例，确保所有实例使用同一个数据库
    _shared_client = None
    _shared_collection = None

    def __init__(self, persist_directory: str = None):
        """初始化向量存储管理器

        参数:
            persist_directory (str): 持久化存储目录路径，默认使用配置中的路径
        """
        self.collection_name = "document_chunks"

        # 使用配置中的绝对路径
        if persist_directory is None:
            persist_directory = _get_default_persist_directory()

        self.persist_directory = persist_directory

        # 确保持久化目录存在
        Path(persist_directory).mkdir(parents=True, exist_ok=True)

        # 使用共享实例，避免每次创建新的数据库连接
        if VectorStore._shared_client is None:
            VectorStore._shared_client = PersistentClient(path=persist_directory)

        self.client = VectorStore._shared_client

        # 创建或获取集合
        if VectorStore._shared_collection is None:
            try:
                VectorStore._shared_collection = self.client.get_or_create_collection(
                    self.collection_name,
                    metadata={"hnsw:space": "cosine"}
                )
            except Exception as e:
                print(f"[VectorStore] 创建集合失败: {e}")
                VectorStore._shared_collection = self.client.get_or_create_collection(
                    self.collection_name
                )

        self.collection = VectorStore._shared_collection
        print(f"[VectorStore] 初始化完成，集合中有 {self.collection.count()} 个文档")

    def add_documents(self, documents: List[Dict[str, Any]]) -> None:
        """添加文档到向量数据库"""
        if not documents:
            print("[VectorStore] 没有文档需要添加")
            return

        ids = []
        embeddings = []
        metadatas = []
        texts = []

        existing_ids = self.collection.get()["ids"]
        existing_count = len(existing_ids)

        for i, doc in enumerate(documents):
            id_val = doc.get("id", f"doc_{existing_count + i}")
            ids.append(id_val)

            # 确保嵌入向量是列表格式
            emb = doc.get("embedding", [])
            if isinstance(emb, np.ndarray):
                emb = emb.tolist()
            embeddings.append(emb)

            metadatas.append({
                "source": doc.get("source", ""),
                "page": doc.get("page", 0),
                "type": doc.get("type", "text")
            })
            texts.append(doc.get("text", ""))

        try:
            self.collection.add(
                ids=ids,
                embeddings=embeddings,
                metadatas=metadatas,
                documents=texts
            )
            print(f"[VectorStore] 成功添加 {len(ids)} 个文档，当前总数: {self.collection.count()}")
            # 更新共享实例
            VectorStore._shared_collection = self.collection
        except Exception as e:
            print(f"[VectorStore] 添加文档失败: {e}")
            raise

    def search(self, query_embedding: List[float], n_results: int = 5) -> List[Dict[str, Any]]:
        """基于向量的搜索"""
        # 使用共享实例或当前实例
        collection = VectorStore._shared_collection or self.collection

        count = collection.count()
        print(f"[VectorStore] 搜索时集合中有 {count} 个文档")

        if count == 0:
            return []

        # 限制返回数量不超过集合中的文档数
        n_results = min(n_results, count)

        if isinstance(query_embedding, np.ndarray):
            query_embedding = query_embedding.tolist()

        try:
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                include=["metadatas", "documents", "distances"]
            )

            formatted_results = []
            if results["documents"] and results["documents"][0]:
                for i, doc in enumerate(results["documents"][0]):
                    formatted_results.append({
                        "text": doc,
                        "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                        "distance": results["distances"][0][i] if results["distances"] else 0.0
                    })

            print(f"[VectorStore] 向量搜索返回 {len(formatted_results)} 个结果")
            return formatted_results
        except Exception as e:
            print(f"[VectorStore] 搜索失败: {e}")
            return []

    def delete_collection(self) -> None:
        """删除向量集合

        功能:
            从向量数据库中删除指定名称的集合"""
        # 删除指定名称的集合
        self.client.delete_collection(self.collection_name)