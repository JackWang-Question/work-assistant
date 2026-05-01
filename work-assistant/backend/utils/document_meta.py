"""
文档元数据管理模块

管理上传文档的元数据，包括原始文件名、上传时间等信息。
使用 JSON 文件持久化存储。
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List
import threading


class DocumentMetaManager:
    """
    文档元数据管理器

    管理上传文档的元数据，包括：
    - 原始文件名与存储文件名的映射
    - 上传时间
    - 文件大小
    """

    def __init__(self, meta_file: str = None):
        """
        初始化元数据管理器

        参数：
            meta_file: 元数据存储文件路径，默认使用 db/document_meta.json
        """
        if meta_file is None:
            from backend.config.paths import DB_DIR
            meta_file = str(DB_DIR / "document_meta.json")

        self.meta_file = Path(meta_file)
        self._lock = threading.Lock()
        self._ensure_file_exists()

    def _ensure_file_exists(self):
        """确保元数据文件存在"""
        self.meta_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.meta_file.exists():
            self._save_metadata({})

    def _load_metadata(self) -> Dict[str, Any]:
        """加载元数据"""
        try:
            with open(self.meta_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return {}

    def _save_metadata(self, data: Dict[str, Any]):
        """保存元数据"""
        with open(self.meta_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def add_document(self, stored_name: str, original_name: str, size: int) -> None:
        """
        添加文档元数据

        参数：
            stored_name: 存储的文件名（UUID格式）
            original_name: 原始文件名
            size: 文件大小（字节）
        """
        with self._lock:
            metadata = self._load_metadata()
            metadata[stored_name] = {
                "original_name": original_name,
                "upload_time": datetime.utcnow().isoformat(),
                "size": size
            }
            self._save_metadata(metadata)

    def get_document(self, stored_name: str) -> Optional[Dict[str, Any]]:
        """
        获取单个文档的元数据

        参数：
            stored_name: 存储的文件名

        返回：
            文档元数据字典，不存在则返回 None
        """
        metadata = self._load_metadata()
        return metadata.get(stored_name)

    def get_all_documents(self) -> Dict[str, Any]:
        """获取所有文档元数据"""
        return self._load_metadata()

    def remove_document(self, stored_name: str) -> Optional[Dict[str, Any]]:
        """
        移除文档元数据

        参数：
            stored_name: 存储的文件名

        返回：
            被移除的文档元数据，不存在则返回 None
        """
        with self._lock:
            metadata = self._load_metadata()
            if stored_name in metadata:
                doc_meta = metadata.pop(stored_name)
                self._save_metadata(metadata)
                return doc_meta
            return None

    def list_documents(self) -> List[Dict[str, Any]]:
        """
        获取文档列表

        返回：
            文档列表，每个元素包含 stored_name, original_name, upload_time, size
        """
        metadata = self._load_metadata()
        documents = []
        for stored_name, info in metadata.items():
            documents.append({
                "stored_name": stored_name,
                "original_name": info.get("original_name", stored_name),
                "upload_time": info.get("upload_time", ""),
                "size": info.get("size", 0)
            })
        # 按上传时间降序排列
        documents.sort(key=lambda x: x["upload_time"], reverse=True)
        return documents

    def sync_with_uploads(self, uploads_dir: Path) -> None:
        """
        同步元数据与 uploads 目录

        对于 uploads 目录中存在但元数据中不存在的文件，补充默认元数据
        对于元数据中存在但 uploads 目录中不存在的文件，删除元数据
        """
        if not uploads_dir.exists():
            return

        metadata = self._load_metadata()
        changed = False

        # 获取 uploads 目录中的所有文件
        actual_files = set()
        for f in uploads_dir.iterdir():
            if f.is_file() and not f.name.startswith('.'):
                actual_files.add(f.name)

                # 如果元数据中没有，补充默认元数据
                if f.name not in metadata:
                    metadata[f.name] = {
                        "original_name": f.name,  # 使用存储名作为默认原名
                        "upload_time": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
                        "size": f.stat().st_size
                    }
                    changed = True

        # 删除元数据中存在但文件不存在的记录
        for stored_name in list(metadata.keys()):
            if stored_name not in actual_files:
                del metadata[stored_name]
                changed = True

        if changed:
            self._save_metadata(metadata)


# 全局单例
document_meta_manager = DocumentMetaManager()
