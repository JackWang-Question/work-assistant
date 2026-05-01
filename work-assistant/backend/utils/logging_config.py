"""
日志配置模块

提供结构化日志输出、日志轮转和敏感信息脱敏功能。
"""

import os
import sys
import json
import logging
import logging.handlers
from datetime import datetime
from typing import Any, Dict, Optional
from pathlib import Path


# 敏感信息关键词（用于脱敏）
SENSITIVE_KEYS = {
    'password', 'passwd', 'pwd', 'secret', 'token', 'api_key', 'apikey',
    'authorization', 'auth', 'credential', 'private_key', 'access_token',
    'refresh_token', 'session_id', 'cookie'
}


def mask_sensitive_data(data: Any, mask: str = "***MASKED***") -> Any:
    """
    脱敏敏感数据

    参数：
        data: 待脱敏的数据（可以是字典、列表、字符串）
        mask: 替换敏感值的掩码

    返回：
        脱敏后的数据
    """
    if isinstance(data, dict):
        return {
            k: mask if k.lower() in SENSITIVE_KEYS else mask_sensitive_data(v, mask)
            for k, v in data.items()
        }
    elif isinstance(data, list):
        return [mask_sensitive_data(item, mask) for item in data]
    elif isinstance(data, str):
        # 检查字符串中是否包含敏感信息模式
        lower_data = data.lower()
        for key in SENSITIVE_KEYS:
            if key in lower_data:
                # 简单替换：找到 key=value 或 key:value 的模式
                import re
                patterns = [
                    rf'{key}\s*=\s*\S+',
                    rf'{key}\s*:\s*\S+',
                    rf'"{key}"\s*:\s*"[^"]*"',
                    rf"'{key}'\s*:\s*'[^']*'",
                ]
                for pattern in patterns:
                    data = re.sub(pattern, f'{key}={mask}', data, flags=re.IGNORECASE)
        return data
    else:
        return data


class JsonFormatter(logging.Formatter):
    """
    JSON 格式化器

    将日志记录格式化为 JSON 字符串，便于日志聚合和分析。
    """

    def __init__(self, include_extra: bool = True):
        super().__init__()
        self.include_extra = include_extra

    def format(self, record: logging.LogRecord) -> str:
        """格式化日志记录为 JSON"""
        log_data = {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }

        # 添加异常信息
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)

        # 添加额外字段
        if self.include_extra:
            extra_fields = {
                k: v for k, v in record.__dict__.items()
                if k not in {
                    'name', 'msg', 'args', 'created', 'filename', 'funcName',
                    'levelname', 'levelno', 'lineno', 'module', 'msecs',
                    'pathname', 'process', 'processName', 'relativeCreated',
                    'stack_info', 'exc_info', 'exc_text', 'thread', 'threadName',
                    'message', 'asctime'
                }
            }
            if extra_fields:
                log_data['extra'] = mask_sensitive_data(extra_fields)

        # 脱敏消息中的敏感信息
        log_data['message'] = mask_sensitive_data(log_data['message'])

        return json.dumps(log_data, ensure_ascii=False)


class SensitiveDataFilter(logging.Filter):
    """
    敏感信息过滤器

    在日志输出前自动脱敏敏感信息。
    """

    def filter(self, record: logging.LogRecord) -> bool:
        """过滤并脱敏日志记录"""
        # 脱敏消息
        if hasattr(record, 'msg') and isinstance(record.msg, str):
            record.msg = mask_sensitive_data(record.msg)

        # 脱敏参数
        if hasattr(record, 'args') and record.args:
            record.args = tuple(
                mask_sensitive_data(arg) if isinstance(arg, (dict, str)) else arg
                for arg in record.args
            ) if isinstance(record.args, tuple) else mask_sensitive_data(record.args)

        return True


def setup_logging(
    level: str = "INFO",
    log_dir: str = "logs",
    max_bytes: int = 10 * 1024 * 1024,  # 10 MB
    backup_count: int = 5,
    json_format: bool = False,
    include_console: bool = True
) -> logging.Logger:
    """
    配置应用日志系统

    参数：
        level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: 日志文件目录
        max_bytes: 单个日志文件最大大小
        backup_count: 保留的日志文件数量
        json_format: 是否使用 JSON 格式
        include_console: 是否输出到控制台

    返回：
        根日志记录器
    """
    # 创建日志目录
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # 获取根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # 清除现有处理器
    root_logger.handlers.clear()

    # 添加敏感信息过滤器
    sensitive_filter = SensitiveDataFilter()

    # 配置控制台处理器
    if include_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.DEBUG)

        if json_format:
            console_handler.setFormatter(JsonFormatter())
        else:
            console_format = logging.Formatter(
                '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            console_handler.setFormatter(console_format)

        console_handler.addFilter(sensitive_filter)
        root_logger.addHandler(console_handler)

    # 配置文件处理器（带轮转）
    log_file = log_path / "app.log"
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)

    if json_format:
        file_handler.setFormatter(JsonFormatter())
    else:
        file_format = logging.Formatter(
            '%(asctime)s | %(levelname)-8s | %(name)s | %(filename)s:%(lineno)d | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_format)

    file_handler.addFilter(sensitive_filter)
    root_logger.addHandler(file_handler)

    # 配置错误日志单独文件
    error_log_file = log_path / "error.log"
    error_handler = logging.handlers.RotatingFileHandler(
        error_log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(JsonFormatter())
    error_handler.addFilter(sensitive_filter)
    root_logger.addHandler(error_handler)

    return root_logger


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的日志记录器

    参数：
        name: 日志记录器名称

    返回：
        日志记录器实例
    """
    return logging.getLogger(name)


# 预定义的日志记录器
class Loggers:
    """常用日志记录器集合"""
    API = 'api'
    AGENT = 'agent'
    RETRIEVAL = 'retrieval'
    MODEL = 'model'
    SECURITY = 'security'
    CACHE = 'cache'


def log_request(
    logger: logging.Logger,
    method: str,
    path: str,
    client_ip: str,
    status_code: int,
    duration_ms: float,
    extra: Optional[Dict] = None
) -> None:
    """
    记录 HTTP 请求日志

    参数：
        logger: 日志记录器
        method: HTTP 方法
        path: 请求路径
        client_ip: 客户端 IP
        status_code: 响应状态码
        duration_ms: 请求耗时（毫秒）
        extra: 额外信息
    """
    log_data = {
        'method': method,
        'path': path,
        'client_ip': client_ip,
        'status_code': status_code,
        'duration_ms': round(duration_ms, 2)
    }

    if extra:
        log_data.update(extra)

    logger.info(
        f"HTTP {method} {path} - {status_code} - {duration_ms:.2f}ms",
        extra=log_data
    )


def log_agent_execution(
    logger: logging.Logger,
    agent_name: str,
    action: str,
    duration_ms: float,
    success: bool,
    extra: Optional[Dict] = None
) -> None:
    """
    记录 Agent 执行日志

    参数：
        logger: 日志记录器
        agent_name: Agent 名称
        action: 执行动作
        duration_ms: 执行耗时
        success: 是否成功
        extra: 额外信息
    """
    log_data = {
        'agent': agent_name,
        'action': action,
        'duration_ms': round(duration_ms, 2),
        'success': success
    }

    if extra:
        log_data.update(extra)

    level = logging.INFO if success else logging.WARNING
    logger.log(level, f"Agent {agent_name} - {action} - {duration_ms:.2f}ms", extra=log_data)


# 初始化默认日志配置（可被应用启动时覆盖）
def init_default_logging():
    """初始化默认日志配置"""
    log_level = os.getenv("LOG_LEVEL", "INFO")
    json_format = os.getenv("LOG_FORMAT", "text").lower() == "json"

    setup_logging(
        level=log_level,
        json_format=json_format
    )
