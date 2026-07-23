"""
迁移脚本：更新向量库中的 source 字段

将 UUID 格式的 source 字段更新为原始文件名

运行：python scripts/migrate_source_field.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.utils.vector_store import VectorStore
from backend.utils.document_meta import document_meta_manager


def migrate_source_field():
    """迁移向量库中的 source 字段"""
    print("=" * 60)
    print("向量库 source 字段迁移工具")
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

    # 连接向量库
    vs = VectorStore()
    total_count = vs.collection.count()
    print(f"\n向量库中共有 {total_count} 条记录")

    # 获取所有数据
    print("\n正在获取所有记录...")
    all_records = vs.collection.get(include=['metadatas', 'documents', 'embeddings'])
    ids = all_records['ids']
    metadatas = all_records['metadatas']
    documents = all_records['documents']
    embeddings = all_records['embeddings']

    # 统计需要更新的记录
    update_count = 0
    update_records = []

    for i, (id_val, meta, doc, emb) in enumerate(zip(ids, metadatas, documents, embeddings)):
        current_source = meta.get('source', '')
        if current_source in stored_to_original:
            new_source = stored_to_original[current_source]
            new_meta = meta.copy()
            new_meta['source'] = new_source
            update_records.append({
                'id': id_val,
                'metadata': new_meta,
                'document': doc,
                'embedding': emb
            })
            update_count += 1
            if update_count % 20 == 0:
                print(f"  已处理 {update_count} 条需要更新的记录...")

    print(f"\n需要更新 {update_count} 条记录")

    if update_count == 0:
        print("没有需要更新的记录，退出")
        return

    # 执行更新
    print("\n正在更新向量库...")
    confirm = input("确认更新？(y/n): ")
    if confirm.lower() != 'y':
        print("取消更新")
        return

    # 分批更新（每批100条）
    batch_size = 100
    for i in range(0, len(update_records), batch_size):
        batch = update_records[i:i + batch_size]
        batch_ids = [r['id'] for r in batch]
        batch_metas = [r['metadata'] for r in batch]
        batch_docs = [r['document'] for r in batch]
        batch_embs = [r['embedding'] for r in batch]

        # 先删除再添加
        vs.collection.delete(ids=batch_ids)
        vs.collection.add(
            ids=batch_ids,
            documents=batch_docs,
            embeddings=batch_embs,
            metadatas=batch_metas
        )
        print(f"  已更新 {min(i + batch_size, len(update_records))}/{len(update_records)} 条")

    print("\n迁移完成！")
    print(f"更新了 {update_count} 条记录")

    # 验证结果
    print("\n验证结果...")
    results = vs.collection.get(limit=5, include=['metadatas'])
    for i, meta in enumerate(results['metadatas'][:5]):
        print(f"  [{i+1}] source: {meta.get('source', 'unknown')}")


if __name__ == "__main__":
    migrate_source_field()
