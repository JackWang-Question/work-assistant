import os
from pathlib import Path
from typing import List, Dict, Any
import uuid
import shutil

from fastapi import UploadFile


class FileHandler:
    """文件处理工具类
    用于处理文件上传、保存和获取文件信息的工具类"""

    def __init__(self, upload_dir: str = "uploads"):
        """初始化文件处理器

        参数:
            upload_dir (str): 上传文件存储目录的路径，默认为 "uploads" """
        self.upload_dir = Path(upload_dir)
        # 确保上传目录存在，如果不存在则创建
        self.upload_dir.mkdir(exist_ok=True)

    async def save_file(self, file: UploadFile) -> str:
        """保存上传的文件到指定目录

        参数:
            file (UploadFile): FastAPI 的 UploadFile 对象，表示上传的文件

        返回:
            str: 保存文件的完整路径

        功能:
            1. 从原始文件名获取文件扩展名
            2. 生成唯一的文件名（使用 UUID 避免文件名冲突）
            3. 构造完整文件路径
            4. 异步读取上传文件的内容并写入到磁盘
            5. 返回文件的完整路径"""
        # 生成唯一文件名 - 从原始文件名获取扩展名
        file_extension = Path(file.filename).suffix
        # 使用 UUID 生成唯一文件名，避免文件名冲突
        unique_filename = f"{uuid.uuid4()}{file_extension}"
        file_path = self.upload_dir / unique_filename

        # 保存文件到磁盘 - 使用二进制写入模式
        with open(file_path, "wb") as buffer:
            # 异步读取文件内容
            content = await file.read()
            # 将内容写入到文件中
            buffer.write(content)

        # 返回文件的完整路径字符串
        return str(file_path)

    def get_file_info(self, file_path: str) -> Dict[str, Any]:
        """获取文件的详细信息

        参数:
            file_path (str): 要获取信息的文件路径

        返回:
            Dict[str, Any]: 包含文件信息的字典，包括:
                - filename: 文件名
                - size: 文件大小（字节）
                - extension: 文件扩展名
                - created_at: 文件创建时间戳

        功能:
            1. 将文件路径转换为 Path 对象
            2. 获取并返回文件的基本信息"""
        # 将文件路径转换为 Path 对象便于操作
        path = Path(file_path)
        # 返回文件的详细信息
        return {
            "filename": path.name,           # 获取文件名（包括扩展名）
            "size": path.stat().st_size,     # 获取文件大小（字节）
            "extension": path.suffix,        # 获取文件扩展名
            "created_at": path.stat().st_ctime  # 获取文件创建时间戳
        }

# 创建程序运行所需的目录
# 确保 uploads 目录存在，用于存储上传的文件
Path("uploads").mkdir(exist_ok=True)
# 确保 knowledge_base 目录存在，用于存储知识库相关文件
Path("knowledge_base").mkdir(exist_ok=True)