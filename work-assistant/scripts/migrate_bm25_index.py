"""
迁移脚本：更新 BM25 索引中的 source 字段

将 UUID 格式的 source 字段更新为原始文件名

运行：python scripts/migrate_bm25_index.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.utils.bm25_index import BM25Index
from backend.utils.document_meta import document_meta_manager


def migrate_bm25_source():
    """迁移 BM25 索引中的 source 字段"""
    print("=" * 60)
    print("BM25 索引 source 字段迁移工具")
    print("=" * 60)

    # 获取 UUID 到原始文件名的映射
    metadata = document_meta_manager.get_all_documents()
    if not metadata:
        print("错误：元数据为空，请确认文档已上传")
        return

    stored_to_original = {}
    for stored_name, info in metadata.items():
        original_name = info.get("original_name", stored_name)
        stored_to_original[stored_name] = original_name

    print(f"\n找到 {len(stored_to_original)} 个文档映射:")
    for stored, original in stored_to_original.items():
        print(f"  {stored} → {original}")

    # 加载 BM25 索引
    bm25_index = BM25Index()

    if bm25_index.bm25 is None:
        print("\n错误：BM25 索引未初始化，请先上传文档")
        return

    documents = bm25_index.documents
    print(f"\nBM25 索引中共有 {len(documents)} 条记录")

    # 统计需要更新的记录
    update_count = 0
    updated_documents = []

    for doc in documents:
        meta = doc.get("metadata", {})
        current_source = meta.get("source", "")

        if current_source in stored_to_original:
            new_source = stored_to_original[current_source]
            new_meta = meta.copy()
            new_meta["source"] = new_source
            new_doc = {
                "text": doc.get("text", ""),
                "metadata": new_meta
            }
            updated_documents.append(new_doc)
            update_count += 1
        else:
            updated_documents.append(doc)

    print(f"\n需要更新 {update_count} 条记录")

    if update_count == 0:
        print("没有需要更新的记录，退出")
        return

    # 确认更新
    print("\n即将更新 BM25 索引...")
    confirm = input("确认更新？(y/n): ")
    if confirm.lower() != 'y':
        print("取消更新")
        return

    # 重建索引
    print("\n正在重建 BM25 索引...")
    bm25_index.build_index(updated_documents)

    print("\n迁移完成！")
    print(f"更新了 {update_count} 条记录")

    # 验证结果
    print("\n验证结果...")
    results = bm25_index.search("图灵笛卡尔", n_results=3)
    for i, result in enumerate(results[:3]):
        source = result.get("metadata", {}).get("source", "unknown")
        print(f"  [{i+1}] source: {source}")


if __name__ == "__main__":
    migrate_bm25_source()
