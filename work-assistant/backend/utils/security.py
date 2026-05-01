"""
安全工具模块

提供 API 安全相关功能，包括：
- 速率限制（基于 IP 和用户）
- 文件上传验证
- 输入清理（XSS/SQL 注入防护）
- API 密钥验证
"""

import os
import time
import re
import hashlib
import secrets
import threading
from typing import Dict, Optional, Callable, List
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


# ==================== 速率限制 ====================

@dataclass
class RateLimitEntry:
    """速率限制条目"""
    count: int = 0
    first_request: datetime = field(default_factory=datetime.now)
    last_request: datetime = field(default_factory=datetime.now)


class RateLimiter:
    """
    基于 IP 的速率限制器

    使用滑动窗口算法实现精确的速率限制，支持配置多个限制规则。

    用法：
        limiter = RateLimiter(max_requests=100, window_seconds=60)
        if limiter.is_allowed(client_ip):
            # 处理请求
        else:
            # 返回 429 错误
    """

    def __init__(
        self,
        max_requests: int = 100,
        window_seconds: int = 60,
        cleanup_interval: int = 300
    ):
        """
        初始化速率限制器

        参数：
            max_requests: 时间窗口内允许的最大请求数
            window_seconds: 时间窗口大小（秒）
            cleanup_interval: 清理过期条目的间隔（秒）
        """
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.cleanup_interval = cleanup_interval

        self._requests: Dict[str, RateLimitEntry] = {}
        self._lock = threading.RLock()
        self._last_cleanup = time.time()

    def is_allowed(self, client_id: str) -> bool:
        """
        检查请求是否被允许

        参数：
            client_id: 客户端标识（通常是 IP 地址或用户 ID）

        返回：
            bool: True 表示允许，False 表示被限制
        """
        now = datetime.now()
        window_start = now - timedelta(seconds=self.window_seconds)

        with self._lock:
            # 定期清理过期条目
            if time.time() - self._last_cleanup > self.cleanup_interval:
                self._cleanup_expired(window_start)

            entry = self._requests.get(client_id)

            if entry is None:
                # 首次请求
                self._requests[client_id] = RateLimitEntry(count=1)
                return True

            # 检查是否在时间窗口内
            if entry.first_request >= window_start:
                # 在窗口内，检查计数
                if entry.count >= self.max_requests:
                    return False
                entry.count += 1
                entry.last_request = now
                return True
            else:
                # 窗口已重置
                self._requests[client_id] = RateLimitEntry(count=1)
                return True

    def get_remaining(self, client_id: str) -> int:
        """获取剩余请求配额"""
        with self._lock:
            entry = self._requests.get(client_id)
            if entry is None:
                return self.max_requests
            return max(0, self.max_requests - entry.count)

    def get_reset_time(self, client_id: str) -> Optional[datetime]:
        """获取配额重置时间"""
        with self._lock:
            entry = self._requests.get(client_id)
            if entry is None:
                return None
            return entry.first_request + timedelta(seconds=self.window_seconds)

    def _cleanup_expired(self, window_start: datetime) -> None:
        """清理过期条目"""
        expired_keys = [
            k for k, v in self._requests.items()
            if v.first_request < window_start
        ]
        for k in expired_keys:
            del self._requests[k]
        self._last_cleanup = time.time()

    def reset(self, client_id: str) -> None:
        """重置指定客户端的限制"""
        with self._lock:
            if client_id in self._requests:
                del self._requests[client_id]


# 全局速率限制器实例
# API 请求限制：每分钟 100 次
api_rate_limiter = RateLimiter(max_requests=100, window_seconds=60)

# 查询请求限制：每分钟 20 次
query_rate_limiter = RateLimiter(max_requests=20, window_seconds=60)

# 上传请求限制：每小时 10 次
upload_rate_limiter = RateLimiter(max_requests=10, window_seconds=3600)


# ==================== 文件上传验证 ====================

# 允许的文件类型及其 MIME 类型
ALLOWED_FILE_TYPES = {
    '.pdf': {'application/pdf'},
    '.doc': {'application/msword'},
    '.docx': {'application/vnd.openxmlformats-officedocument.wordprocessingml.document'},
    '.txt': {'text/plain'},
    '.jpg': {'image/jpeg'},
    '.jpeg': {'image/jpeg'},
    '.png': {'image/png'},
}

# 最大文件大小（字节）
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

# 危险文件扩展名
DANGEROUS_EXTENSIONS = {
    '.exe', '.dll', '.bat', '.cmd', '.sh', '.ps1',
    '.vbs', '.js', '.jar', '.msi', '.com', '.scr'
}


class FileValidationError(Exception):
    """文件验证错误"""
    pass


def validate_file_upload(
    filename: str,
    content_type: str,
    file_size: int,
    file_content: Optional[bytes] = None
) -> Dict[str, any]:
    """
    验证上传的文件

    参数：
        filename: 文件名
        content_type: MIME 类型
        file_size: 文件大小（字节）
        file_content: 文件内容（可选，用于深度验证）

    返回：
        验证结果字典，包含 is_valid 和 message

    抛出：
        FileValidationError: 验证失败时
    """
    # 检查文件名是否为空
    if not filename:
        raise FileValidationError("文件名不能为空")

    # 获取文件扩展名
    ext = Path(filename).suffix.lower()

    # 检查危险扩展名
    if ext in DANGEROUS_EXTENSIONS:
        raise FileValidationError(f"不允许上传 {ext} 类型的文件")

    # 检查文件类型是否允许
    if ext not in ALLOWED_FILE_TYPES:
        allowed = ', '.join(ALLOWED_FILE_TYPES.keys())
        raise FileValidationError(f"不支持的文件类型，允许的类型: {allowed}")

    # 检查 MIME 类型
    if content_type and content_type not in ALLOWED_FILE_TYPES[ext]:
        # 某些浏览器可能不发送正确的 MIME 类型，跳过 MIME 检查
        logger.warning(f"MIME 类型不匹配: {content_type} vs {ALLOWED_FILE_TYPES[ext]}")

    # 检查文件大小
    if file_size > MAX_FILE_SIZE:
        max_mb = MAX_FILE_SIZE / (1024 * 1024)
        raise FileValidationError(f"文件大小超出限制，最大允许 {max_mb:.0f} MB")

    if file_size == 0:
        raise FileValidationError("文件内容为空")

    # 深度验证（如果提供了文件内容）
    if file_content:
        # PDF 魔数验证
        if ext == '.pdf' and not file_content[:4] == b'%PDF':
            raise FileValidationError("无效的 PDF 文件")

        # 图片魔数验证
        if ext in {'.jpg', '.jpeg'} and not file_content[:2] == b'\xff\xd8':
            raise FileValidationError("无效的 JPEG 文件")

        if ext == '.png' and not file_content[:8] == b'\x89PNG\r\n\x1a\n':
            raise FileValidationError("无效的 PNG 文件")

    return {
        'is_valid': True,
        'extension': ext,
        'size': file_size
    }


def sanitize_filename(filename: str) -> str:
    """
    清理文件名，移除危险字符

    参数：
        filename: 原始文件名

    返回：
        清理后的安全文件名
    """
    # 移除路径遍历字符
    filename = filename.replace('..', '').replace('/', '').replace('\\', '')

    # 仅保留字母、数字、中文、下划线、连字符和点
    filename = re.sub(r'[^\w一-鿿.-]', '_', filename)

    # 限制长度
    name, ext = os.path.splitext(filename)
    if len(name) > 200:
        name = name[:200]

    return name + ext


# ==================== 输入清理 ====================

# XSS 危险字符正则
XSS_PATTERNS = [
    r'<script[^>]*>.*?</script>',
    r'javascript:',
    r'on\w+\s*=',
    r'<iframe',
    r'<object',
    r'<embed',
]

# SQL 注入危险模式
SQL_INJECTION_PATTERNS = [
    r"['\"]\s*(OR|AND)\s*['\"]?\d*['\"]?\s*=\s*['\"]?\d*['\"]?",
    r';\s*(DROP|DELETE|UPDATE|INSERT|EXEC)',
    r'UNION\s+SELECT',
    r'--\s*$',
    r'/\\*.*\\*/',
]


def sanitize_input(text: str, max_length: int = 10000) -> str:
    """
    清理用户输入，防止 XSS 和 SQL 注入

    参数：
        text: 用户输入文本
        max_length: 最大允许长度

    返回：
        清理后的安全文本
    """
    if not text:
        return text

    # 限制长度
    if len(text) > max_length:
        text = text[:max_length]

    # HTML 实体编码
    html_escape_table = {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#x27;',
        '/': '&#x2F;',
    }

    for char, entity in html_escape_table.items():
        text = text.replace(char, entity)

    return text


def detect_xss(text: str) -> bool:
    """
    检测输入是否包含 XSS 攻击模式

    参数：
        text: 待检测文本

    返回：
        bool: True 表示检测到威胁
    """
    text_lower = text.lower()
    for pattern in XSS_PATTERNS:
        if re.search(pattern, text_lower, re.IGNORECASE | re.DOTALL):
            logger.warning(f"检测到可能的 XSS 攻击: {text[:100]}")
            return True
    return False


def detect_sql_injection(text: str) -> bool:
    """
    检测输入是否包含 SQL 注入模式

    参数：
        text: 待检测文本

    返回：
        bool: True 表示检测到威胁
    """
    text_upper = text.upper()
    for pattern in SQL_INJECTION_PATTERNS:
        if re.search(pattern, text_upper, re.IGNORECASE):
            logger.warning(f"检测到可能的 SQL 注入: {text[:100]}")
            return True
    return False


def validate_question_input(question: str) -> Dict[str, any]:
    """
    验证用户问题输入

    参数：
        question: 用户问题

    返回：
        验证结果字典

    抛出：
        ValueError: 输入无效时
    """
    if not question:
        raise ValueError("问题不能为空")

    # 去除首尾空白
    question = question.strip()

    # 检查长度
    if len(question) < 2:
        raise ValueError("问题长度至少需要 2 个字符")

    if len(question) > 5000:
        raise ValueError("问题长度不能超过 5000 个字符")

    # 检测攻击模式
    if detect_xss(question):
        raise ValueError("输入包含不允许的内容")

    if detect_sql_injection(question):
        raise ValueError("输入包含不允许的内容")

    return {
        'is_valid': True,
        'sanitized': sanitize_input(question)
    }


# ==================== API 密钥验证 ====================

class APIKeyManager:
    """
    API 密钥管理器

    支持密钥生成、验证和管理功能。
    """

    def __init__(self):
        self._keys: Dict[str, Dict] = {}
        self._lock = threading.RLock()

    def generate_key(self, user_id: str, expires_days: int = 30) -> str:
        """
        生成新的 API 密钥

        参数：
            user_id: 用户标识
            expires_days: 过期天数

        返回：
            生成的 API 密钥
        """
        key = secrets.token_urlsafe(32)
        key_hash = hashlib.sha256(key.encode()).hexdigest()

        with self._lock:
            self._keys[key_hash] = {
                'user_id': user_id,
                'created_at': datetime.now(),
                'expires_at': datetime.now() + timedelta(days=expires_days),
                'is_active': True
            }

        return key

    def validate_key(self, api_key: str) -> bool:
        """
        验证 API 密钥

        参数：
            api_key: 待验证的密钥

        返回：
            bool: True 表示有效
        """
        if not api_key:
            return False

        key_hash = hashlib.sha256(api_key.encode()).hexdigest()

        with self._lock:
            key_info = self._keys.get(key_hash)
            if key_info is None:
                return False

            if not key_info['is_active']:
                return False

            if datetime.now() > key_info['expires_at']:
                return False

            return True

    def revoke_key(self, api_key: str) -> bool:
        """撤销 API 密钥"""
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()

        with self._lock:
            if key_hash in self._keys:
                self._keys[key_hash]['is_active'] = False
                return True
            return False


# 全局 API 密钥管理器
api_key_manager = APIKeyManager()


# ==================== 辅助函数 ====================

def get_client_ip(request) -> str:
    """
    从请求中获取客户端 IP 地址

    支持代理服务器传递的 X-Forwarded-For 头
    """
    # 检查代理头
    forwarded_for = request.headers.get('X-Forwarded-For')
    if forwarded_for:
        # 取第一个 IP（最原始的客户端 IP）
        return forwarded_for.split(',')[0].strip()

    # 检查真实 IP 头
    real_ip = request.headers.get('X-Real-IP')
    if real_ip:
        return real_ip

    # 使用连接的客户端地址
    if hasattr(request, 'client') and request.client:
        return request.client.host

    return 'unknown'


def check_request_security(request) -> Dict[str, any]:
    """
    综合安全检查

    参数：
        request: FastAPI 请求对象

    返回：
        安全检查结果字典
    """
    client_ip = get_client_ip(request)

    # 检查速率限制
    api_allowed = api_rate_limiter.is_allowed(client_ip)

    return {
        'client_ip': client_ip,
        'api_rate_allowed': api_allowed,
        'api_remaining': api_rate_limiter.get_remaining(client_ip),
        'api_reset_time': api_rate_limiter.get_reset_time(client_ip)
    }
