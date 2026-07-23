"""
路径配置模块

统一管理项目中所有数据存储路径，确保无论从哪个目录启动，
数据文件都会存储在正确的位置。
"""

import os
from pathlib import Path


def get_project_root() -> Path:
    """
    获取项目根目录的绝对路径

    通过查找 backend 目录来确定项目根目录位置
    """
    # 从当前文件位置向上查找项目根目录
    current_file = Path(__file__).resolve()

    # 当前文件在 backend/config/ 下，向上两级就是项目根目录
    project_root = current_file.parent.parent.parent

    # 验证是否找到了正确的根目录（检查 backend 目录是否存在）
    if (project_root / "backend").exists():
        return project_root

    # 如果上面的方法失败，尝试从当前工作目录查找
    cwd = Path.cwd()
    if (cwd / "backend").exists():
        return cwd

    # 最后尝试从环境变量获取
    env_root = os.environ.get("PROJECT_ROOT")
    if env_root:
        return Path(env_root)

    # 默认返回当前工作目录
    return cwd


# 项目根目录
PROJECT_ROOT = get_project_root()

# 数据存储目录（统一放在 db/ 下）
DB_DIR = PROJECT_ROOT / "db"
DB_DIR.mkdir(parents=True, exist_ok=True)

# 各类数据文件路径
CHROMA_DB_PATH = DB_DIR / "chroma_db"
BM25_INDEX_PATH = DB_DIR / "bm25_index.pkl"
METRICS_DB_PATH = DB_DIR / "metrics.db"
EVALUATION_DB_PATH = DB_DIR / "evaluation.db"
EVAL_DATASET_PATH = PROJECT_ROOT / "data" / "eval_dataset.json"
DOCUMENT_CACHE_PATH = DB_DIR / "cache" / "documents"

# 其他目录
LOGS_DIR = PROJECT_ROOT / "logs"
UPLOADS_DIR = PROJECT_ROOT / "uploads"

# 确保所有目录存在
CHROMA_DB_PATH.mkdir(parents=True, exist_ok=True)
DOCUMENT_CACHE_PATH.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def ensure_data_dirs():
    """
    确保所有数据目录都存在

    在应用启动时调用此函数，确保所有必要的目录都已创建
    """
    dirs = [
        DB_DIR,
        CHROMA_DB_PATH,
        DOCUMENT_CACHE_PATH.parent,
        DOCUMENT_CACHE_PATH,
        LOGS_DIR,
        UPLOADS_DIR,
    ]

    for dir_path in dirs:
        dir_path.mkdir(parents=True, exist_ok=True)

    return True


# 打印路径信息（用于调试）
def print_paths():
    """打印所有配置的路径"""
    print("=" * 50)
    print("项目路径配置")
    print("=" * 50)
    print(f"项目根目录:    {PROJECT_ROOT}")
    print(f"数据库目录:    {DB_DIR}")
    print(f"向量数据库:    {CHROMA_DB_PATH}")
    print(f"BM25索引:      {BM25_INDEX_PATH}")
    print(f"指标数据库:    {METRICS_DB_PATH}")
    print(f"评估数据库:    {EVALUATION_DB_PATH}")
    print(f"文档缓存:      {DOCUMENT_CACHE_PATH}")
    print(f"日志目录:      {LOGS_DIR}")
    print(f"上传目录:      {UPLOADS_DIR}")
    print("=" * 50)