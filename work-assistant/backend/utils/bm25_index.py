# 导入所需的库
# rank_bm25：实现BM25算法的库（需要先安装：pip install rank-bm25）
from rank_bm25 import BM25Plus
# pickle：用于将对象序列化保存到文件或从文件加载
import pickle
# 类型提示，使代码更清晰易读
from typing import List, Dict, Any


def _get_default_index_file():
    """获取默认的索引文件路径"""
    from backend.config.paths import BM25_INDEX_PATH
    return str(BM25_INDEX_PATH)


class BM25Index:
    """
    BM25 索引管理类

    这个类用于创建和管理基于BM25算法的搜索索引
    BM25是一种用于信息检索的排名函数，在搜索引擎和文档检索系统中广泛使用
    它能够根据查询与文档的相关性对结果进行排序
    """

    # 类级别共享实例，确保所有实例使用同一个索引
    _shared_bm25 = None
    _shared_documents = []

    def __init__(self, index_file: str = None):
        """
        初始化BM25索引管理器

        参数:
        index_file (str): 存储索引数据的文件名，默认使用配置中的路径
        """
        # 使用配置中的绝对路径
        if index_file is None:
            index_file = _get_default_index_file()

        # 存储索引文件的名称
        self.index_file = index_file

        # 使用共享实例
        self.bm25 = BM25Index._shared_bm25
        self.documents = BM25Index._shared_documents

        # 首次初始化时尝试加载已有的索引
        if BM25Index._shared_bm25 is None:
            self.load_index()

    def build_index(self, documents: List[Dict[str, Any]]) -> None:
        """
        构建BM25索引

        参数:
        documents (List[Dict[str, Any]]): 文档列表，每个文档是包含"text"和可选"metadata"的字典
        """
        # 将传入的文档存储到实例变量中
        self.documents = documents
        BM25Index._shared_documents = documents

        # 从每个文档中提取文本内容
        doc_texts = [doc.get("text", "") for doc in documents]

        # 分词处理 - 支持中文分词
        tokenized_docs = []
        for doc in doc_texts:
            # 简单的中英文分词：按空格分割 + 按字符分割中文
            tokens = []
            for word in doc.split():
                # 如果是英文单词，直接添加
                if word.isascii():
                    tokens.append(word.lower())
                else:
                    # 中文按字符分割
                    tokens.extend(list(word))
            tokenized_docs.append(tokens)

        # 使用BM25Plus算法创建索引对象
        self.bm25 = BM25Plus(tokenized_docs)
        BM25Index._shared_bm25 = self.bm25

        # 保存索引到文件
        self.save_index()

    def search(self, query: str, n_results: int = 5) -> List[Dict[str, Any]]:
        """
        基于BM25的搜索功能
        """
        # 使用共享实例
        bm25 = BM25Index._shared_bm25 or self.bm25
        documents = BM25Index._shared_documents or self.documents

        # 如果索引尚未构建则返回空列表
        if bm25 is None:
            return []

        # 对查询字符串进行分词处理（支持中文）
        tokens = []
        for word in query.split():
            if word.isascii():
                tokens.append(word.lower())
            else:
                tokens.extend(list(word))

        # 使用BM25算法计算相关性得分
        doc_scores = bm25.get_scores(tokens)

        # 获取得分最高的前n个文档
        top_indices = sorted(range(len(doc_scores)), key=lambda i: doc_scores[i], reverse=True)[:n_results]

        # 准备返回结果
        results = []
        for idx in top_indices:
            if idx < len(documents):
                doc = documents[idx]
                results.append({
                    "text": doc.get("text", ""),
                    "metadata": doc.get("metadata", {}),
                    "score": float(doc_scores[idx])
                })

        return results

    def save_index(self) -> None:
        """
        将索引保存到文件

        作用:
        - 将BM25对象和文档列表序列化保存
        - 使得系统重启后可以快速加载已构建的索引
        """
        # 只有当索引已构建时才保存
        if self.bm25 is not None:
            # 准备要保存的数据
            data = {
                "bm25": self.bm25,        # BM25索引对象
                "documents": self.documents  # 文档列表
            }
            # 使用pickle将数据写入文件
            with open(self.index_file, "wb") as f:
                pickle.dump(data, f)

    def load_index(self) -> None:
        """
        从文件加载已有的索引
        """
        try:
            with open(self.index_file, "rb") as f:
                data = pickle.load(f)
                self.bm25 = data["bm25"]
                self.documents = data["documents"]
                # 更新共享实例
                BM25Index._shared_bm25 = self.bm25
                BM25Index._shared_documents = self.documents
        except FileNotFoundError:
            self.bm25 = None
            self.documents = []
            BM25Index._shared_bm25 = None
            BM25Index._shared_documents = []
        except Exception as e:
            print(f"[BM25Index] 加载索引失败: {e}")
            self.bm25 = None
            self.documents = []