"""
缓存工具模块

提供多层缓存能力，包括内存缓存和文件缓存，
用于优化系统性能，减少重复计算和API调用。
"""

import os
import json
import hashlib
import time
import threading
from typing import Any, Optional, Callable
from functools import wraps, lru_cache
from pathlib import Path
from collections import OrderedDict


class LRUCache:
    """
    线程安全的 LRU 缓存实现

    特性：
        - 自动淘汰最近最少使用的条目
        - 支持过期时间设置
        - 线程安全操作
    """

    def __init__(self, max_size: int = 1000, ttl_seconds: int = 3600):
        """
        初始化 LRU 缓存

        参数：
            max_size: 最大缓存条目数
            ttl_seconds: 缓存过期时间（秒）
        """
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cache: OrderedDict = OrderedDict()
        self._lock = threading.RLock()

    def _generate_key(self, *args, **kwargs) -> str:
        """生成缓存键"""
        key_data = str(args) + str(sorted(kwargs.items()))
        return hashlib.md5(key_data.encode()).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        with self._lock:
            if key not in self._cache:
                return None

            entry = self._cache[key]

            # 检查是否过期
            if time.time() - entry['timestamp'] > self.ttl_seconds:
                del self._cache[key]
                return None

            # 移动到末尾（最近使用）
            self._cache.move_to_end(key)
            return entry['value']

    def set(self, key: str, value: Any) -> None:
        """设置缓存值"""
        with self._lock:
            if key in self._cache:
                del self._cache[key]

            self._cache[key] = {
                'value': value,
                'timestamp': time.time()
            }

            # 超出容量时删除最旧的条目
            while len(self._cache) > self.max_size:
                self._cache.popitem(last=False)

    def delete(self, key: str) -> bool:
        """删除缓存条目"""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False

    def clear(self) -> None:
        """清空缓存"""
        with self._lock:
            self._cache.clear()

    def get_stats(self) -> dict:
        """获取缓存统计信息"""
        with self._lock:
            return {
                'size': len(self._cache),
                'max_size': self.max_size,
                'ttl_seconds': self.ttl_seconds
            }


class FileCache:
    """
    文件系统缓存实现

    用于持久化缓存数据，适用于文档处理结果等大数据缓存。
    """

    def __init__(self, cache_dir: str = None, ttl_seconds: int = 86400):
        """
        初始化文件缓存

        参数：
            cache_dir: 缓存目录，默认使用配置中的路径
            ttl_seconds: 缓存过期时间（秒）
        """
        # 使用配置中的绝对路径
        if cache_dir is None:
            from backend.config.paths import DOCUMENT_CACHE_PATH
            cache_dir = str(DOCUMENT_CACHE_PATH)

        self.cache_dir = Path(cache_dir)
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()

        # 确保缓存目录存在
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_file_path(self, key: str) -> Path:
        """获取缓存文件路径"""
        safe_key = hashlib.md5(key.encode()).hexdigest()
        return self.cache_dir / f"{safe_key}.json"

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        file_path = self._get_file_path(key)

        with self._lock:
            if not file_path.exists():
                return None

            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    entry = json.load(f)

                # 检查过期
                if time.time() - entry['timestamp'] > self.ttl_seconds:
                    file_path.unlink()
                    return None

                return entry['value']
            except (json.JSONDecodeError, KeyError):
                return None

    def set(self, key: str, value: Any) -> None:
        """设置缓存值"""
        file_path = self._get_file_path(key)

        with self._lock:
            entry = {
                'value': value,
                'timestamp': time.time(),
                'key': key
            }
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(entry, f, ensure_ascii=False, indent=2)

    def delete(self, key: str) -> bool:
        """删除缓存条目"""
        file_path = self._get_file_path(key)

        with self._lock:
            if file_path.exists():
                file_path.unlink()
                return True
            return False

    def clear(self) -> None:
        """清空缓存"""
        with self._lock:
            for file_path in self.cache_dir.glob("*.json"):
                file_path.unlink()

    def cleanup_expired(self) -> int:
        """清理过期缓存，返回清理的条目数"""
        count = 0
        current_time = time.time()

        with self._lock:
            for file_path in self.cache_dir.glob("*.json"):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        entry = json.load(f)

                    if current_time - entry['timestamp'] > self.ttl_seconds:
                        file_path.unlink()
                        count += 1
                except (json.JSONDecodeError, KeyError):
                    file_path.unlink()
                    count += 1

        return count


# ==================== 全局缓存实例 ====================

# 查询结果缓存（内存）

query_cache = LRUCache(max_size=500, ttl_seconds=1800)

# 向量检索缓存（内存）
vector_cache = LRUCache(max_size=1000, ttl_seconds=3600)

# 文档处理缓存（文件）- 使用配置中的默认路径
document_cache = FileCache(ttl_seconds=86400)

# 嵌入向量缓存（内存）
embedding_cache = LRUCache(max_size=2000, ttl_seconds=7200)


# ==================== 缓存装饰器 ====================

def cached(cache: LRUCache, key_prefix: str = ""):
    """
    缓存装饰器工厂

    用法：
        @cached(query_cache, "query")
        def process_query(question: str):
            ...

    参数：
        cache: 缓存实例
        key_prefix: 键前缀
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 生成缓存键
            key = f"{key_prefix}:{cache._generate_key(*args, **kwargs)}"

            # 尝试从缓存获取
            result = cache.get(key)
            if result is not None:
                return result

            # 执行函数并缓存结果
            result = func(*args, **kwargs)
            cache.set(key, result)

            return result
        return wrapper
    return decorator


def cached_async(cache: LRUCache, key_prefix: str = ""):
    """
    异步缓存装饰器工厂
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            key = f"{key_prefix}:{cache._generate_key(*args, **kwargs)}"

            result = cache.get(key)
            if result is not None:
                return result

            result = await func(*args, **kwargs)
            cache.set(key, result)

            return result
        return wrapper
    return decorator


# ==================== 辅助函数 ====================

def get_cache_stats() -> dict:
    """获取所有缓存的统计信息"""
    return {
        'query_cache': query_cache.get_stats(),
        'vector_cache': vector_cache.get_stats(),
        'embedding_cache': embedding_cache.get_stats()
    }


def clear_all_caches() -> None:
    """清空所有缓存"""
    query_cache.clear()
    vector_cache.clear()
    embedding_cache.clear()
    document_cache.clear()
