#!/usr/bin/env python3
"""
数据库清理脚本

清理所有测试数据，包括：
- 指标数据库（metrics.db）
- 评估数据库（evaluation.db）
- 向量数据库（chroma_db）
- BM25 索引
- 文档缓存
- 上传的文件（可选）
"""

import os
import sys
import shutil
import sqlite3
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from backend.config.paths import (
    DB_DIR, CHROMA_DB_PATH, BM25_INDEX_PATH,
    METRICS_DB_PATH, EVALUATION_DB_PATH,
    DOCUMENT_CACHE_PATH, UPLOADS_DIR
)


def clear_table(db_path: str, table_name: str) -> int:
    """清空指定表的数据，返回删除的行数"""
    if not Path(db_path).exists():
        return 0

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # 先获取行数
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        count = cursor.fetchone()[0]

        # 清空表
        cursor.execute(f"DELETE FROM {table_name}")
        conn.commit()

        return count
    except sqlite3.OperationalError as e:
        # 表不存在
        if "no such table" in str(e):
            return 0
        raise
    finally:
        conn.close()


def clear_sqlite_db(db_path: str, tables: list) -> dict:
    """清空数据库中指定表的数据"""
    result = {"path": str(db_path), "tables": {}, "total": 0}

    if not Path(db_path).exists():
        result["exists"] = False
        return result

    result["exists"] = True

    for table in tables:
        count = clear_table(db_path, table)
        result["tables"][table] = count
        result["total"] += count

    return result


def clear_directory(dir_path: Path, name: str) -> dict:
    """清空目录内容"""
    result = {"path": str(dir_path), "name": name}

    if not dir_path.exists():
        result["exists"] = False
        return result

    result["exists"] = True

    # 计算文件数量和大小
    file_count = 0
    total_size = 0
    for f in dir_path.rglob("*"):
        if f.is_file():
            file_count += 1
            total_size += f.stat().st_size

    result["file_count"] = file_count
    result["size_mb"] = total_size / (1024 * 1024)

    # 删除内容
    if file_count > 0:
        for item in dir_path.iterdir():
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()

    return result


def delete_file(file_path: Path) -> dict:
    """删除单个文件"""
    result = {"path": str(file_path)}

    if not file_path.exists():
        result["exists"] = False
        return result

    result["exists"] = True
    result["size_kb"] = file_path.stat().st_size / 1024

    file_path.unlink()

    return result


def clean_all(include_uploads: bool = False, confirm: bool = True):
    """
    清理所有测试数据

    参数:
        include_uploads: 是否同时清理上传的文件
        confirm: 是否需要确认
    """
    print("=" * 60)
    print("🗑️  数据库清理工具")
    print("=" * 60)
    print()

    # 显示将要清理的内容
    print("📍 数据库路径:")
    print(f"   - 指标数据库: {METRICS_DB_PATH}")
    print(f"   - 评估数据库: {EVALUATION_DB_PATH}")
    print(f"   - 向量数据库: {CHROMA_DB_PATH}")
    print(f"   - BM25索引:   {BM25_INDEX_PATH}")
    print(f"   - 文档缓存:   {DOCUMENT_CACHE_PATH}")
    if include_uploads:
        print(f"   - 上传文件:   {UPLOADS_DIR}")
    print()

    if confirm:
        response = input("⚠️  确认清理所有测试数据? [y/N]: ").strip().lower()
        if response != "y":
            print("❌ 已取消")
            return
        print()

    results = []

    # 1. 清理指标数据库
    print("🔄 正在清理指标数据库...")
    r = clear_sqlite_db(
        str(METRICS_DB_PATH),
        ["traces", "bad_cases", "metrics"]
    )
    results.append(r)
    if r.get("exists"):
        print(f"   ✅ traces: {r['tables'].get('traces', 0)} 条")
        print(f"   ✅ bad_cases: {r['tables'].get('bad_cases', 0)} 条")
        print(f"   ✅ metrics: {r['tables'].get('metrics', 0)} 条")
    else:
        print("   ⚠️ 数据库不存在")

    # 2. 清理评估数据库
    print("🔄 正在清理评估数据库...")
    r = clear_sqlite_db(
        str(EVALUATION_DB_PATH),
        ["evaluations", "evaluation_samples", "evaluation_metrics"]
    )
    results.append(r)
    if r.get("exists"):
        print(f"   ✅ evaluations: {r['tables'].get('evaluations', 0)} 条")
        print(f"   ✅ evaluation_samples: {r['tables'].get('evaluation_samples', 0)} 条")
        print(f"   ✅ evaluation_metrics: {r['tables'].get('evaluation_metrics', 0)} 条")
    else:
        print("   ⚠️ 数据库不存在")

    # 3. 清理向量数据库
    print("🔄 正在清理向量数据库...")
    r = clear_directory(CHROMA_DB_PATH, "ChromaDB")
    results.append(r)
    if r.get("exists") and r.get("file_count", 0) > 0:
        print(f"   ✅ 已清理 {r['file_count']} 个文件 ({r['size_mb']:.2f} MB)")
    else:
        print("   ⚠️ 目录为空或不存在")

    # 4. 清理 BM25 索引
    print("🔄 正在清理 BM25 索引...")
    r = delete_file(BM25_INDEX_PATH)
    results.append(r)
    if r.get("exists"):
        print(f"   ✅ 已删除 ({r['size_kb']:.2f} KB)")
    else:
        print("   ⚠️ 文件不存在")

    # 5. 清理文档缓存
    print("🔄 正在清理文档缓存...")
    r = clear_directory(DOCUMENT_CACHE_PATH, "DocumentCache")
    results.append(r)
    if r.get("exists") and r.get("file_count", 0) > 0:
        print(f"   ✅ 已清理 {r['file_count']} 个文件 ({r['size_mb']:.2f} MB)")
    else:
        print("   ⚠️ 目录为空或不存在")

    # 6. 可选：清理上传文件
    if include_uploads:
        print("🔄 正在清理上传文件...")
        r = clear_directory(UPLOADS_DIR, "Uploads")
        results.append(r)
        if r.get("exists") and r.get("file_count", 0) > 0:
            print(f"   ✅ 已清理 {r['file_count']} 个文件 ({r['size_mb']:.2f} MB)")
        else:
            print("   ⚠️ 目录为空或不存在")

    print()
    print("=" * 60)
    print("✅ 清理完成!")
    print("=" * 60)


def main():
    """命令行入口"""
    import argparse

    parser = argparse.ArgumentParser(description="清理数据库测试数据")
    parser.add_argument(
        "--uploads", "-u",
        action="store_true",
        help="同时清理上传的文件"
    )
    parser.add_argument(
        "--yes", "-y",
        action="store_true",
        help="跳过确认直接执行"
    )
    parser.add_argument(
        "--status", "-s",
        action="store_true",
        help="只显示状态，不执行清理"
    )

    args = parser.parse_args()

    if args.status:
        show_status()
    else:
        clean_all(include_uploads=args.uploads, confirm=not args.yes)


def show_status():
    """显示数据库状态"""
    print("=" * 60)
    print("📊 数据库状态")
    print("=" * 60)

    # 指标数据库
    if METRICS_DB_PATH.exists():
        conn = sqlite3.connect(str(METRICS_DB_PATH))
        cursor = conn.cursor()

        print("\n📈 指标数据库 (metrics.db):")
        for table in ["traces", "bad_cases", "metrics"]:
            try:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                count = cursor.fetchone()[0]
                print(f"   - {table}: {count} 条")
            except:
                print(f"   - {table}: 表不存在")

        conn.close()
    else:
        print("\n📈 指标数据库: 不存在")

    # 评估数据库
    if EVALUATION_DB_PATH.exists():
        conn = sqlite3.connect(str(EVALUATION_DB_PATH))
        cursor = conn.cursor()

        print("\n📋 评估数据库 (evaluation.db):")
        for table in ["evaluations", "evaluation_samples", "evaluation_metrics"]:
            try:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                count = cursor.fetchone()[0]
                print(f"   - {table}: {count} 条")
            except:
                print(f"   - {table}: 表不存在")

        conn.close()
    else:
        print("\n📋 评估数据库: 不存在")

    # 向量数据库
    print("\n🗃️ 向量数据库 (chroma_db):")
    if CHROMA_DB_PATH.exists():
        file_count = sum(1 for _ in CHROMA_DB_PATH.rglob("*") if _.is_file())
        total_size = sum(f.stat().st_size for f in CHROMA_DB_PATH.rglob("*") if f.is_file())
        print(f"   - 文件数: {file_count}")
        print(f"   - 大小: {total_size / (1024*1024):.2f} MB")
    else:
        print("   - 不存在")

    # BM25 索引
    print("\n🔍 BM25 索引:")
    if BM25_INDEX_PATH.exists():
        print(f"   - 大小: {BM25_INDEX_PATH.stat().st_size / 1024:.2f} KB")
    else:
        print("   - 不存在")

    # 上传文件
    print("\n📁 上传文件 (uploads):")
    if UPLOADS_DIR.exists():
        file_count = sum(1 for _ in UPLOADS_DIR.iterdir() if _.is_file())
        total_size = sum(f.stat().st_size for f in UPLOADS_DIR.iterdir() if f.is_file())
        print(f"   - 文件数: {file_count}")
        print(f"   - 大小: {total_size / (1024*1024):.2f} MB")
    else:
        print("   - 不存在")

    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
