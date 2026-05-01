"""
错误处理和重试机制模块

提供 API 调用重试、熔断降级等容错能力，
确保系统在网络波动或服务不稳定时仍能保持可用。
"""

import time
import logging
import threading
from typing import Callable, Any, Optional, List, Type
from functools import wraps
from enum import Enum
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """熔断器状态"""
    CLOSED = "closed"        # 正常状态，允许请求通过
    OPEN = "open"           # 熔断状态，拒绝所有请求
    HALF_OPEN = "half_open" # 半开状态，允许少量请求测试


class RetryError(Exception):
    """重试失败异常"""
    def __init__(self, message: str, attempts: int, last_exception: Exception):
        self.message = message
        self.attempts = attempts
        self.last_exception = last_exception
        super().__init__(message)


class CircuitBreaker:
    """
    熔断器实现

    用于保护系统免受过载请求，在检测到连续失败后暂时阻断请求，
    给下游服务恢复时间。支持自动恢复和手动重置。

    状态转换：
        CLOSED -> OPEN: 连续失败次数达到阈值
        OPEN -> HALF_OPEN: 经过冷却时间
        HALF_OPEN -> CLOSED: 测试请求成功
        HALF_OPEN -> OPEN: 测试请求失败
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        half_open_max_calls: int = 3
    ):
        """
        初始化熔断器

        参数：
            name: 熔断器名称（用于日志）
            failure_threshold: 触发熔断的连续失败次数
            recovery_timeout: 熔断后恢复时间（秒）
            half_open_max_calls: 半开状态下允许的最大测试请求数
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[datetime] = None
        self._half_open_calls = 0
        self._lock = threading.RLock()

    @property
    def state(self) -> CircuitState:
        """获取当前状态（会自动检查状态转换）"""
        with self._lock:
            self._check_state_transition()
            return self._state

    def _check_state_transition(self) -> None:
        """检查并执行状态转换"""
        if self._state == CircuitState.OPEN:
            # 检查是否过了冷却时间
            if self._last_failure_time:
                elapsed = datetime.now() - self._last_failure_time
                if elapsed >= timedelta(seconds=self.recovery_timeout):
                    self._transition_to(CircuitState.HALF_OPEN)

    def _transition_to(self, new_state: CircuitState) -> None:
        """状态转换"""
        old_state = self._state
        self._state = new_state

        if new_state == CircuitState.HALF_OPEN:
            self._half_open_calls = 0
        elif new_state == CircuitState.CLOSED:
            self._failure_count = 0
            self._success_count = 0

        logger.info(f"熔断器 [{self.name}] 状态转换: {old_state.value} -> {new_state.value}")

    def can_execute(self) -> bool:
        """检查是否允许执行请求"""
        with self._lock:
            self._check_state_transition()

            if self._state == CircuitState.CLOSED:
                return True
            elif self._state == CircuitState.OPEN:
                return False
            elif self._state == CircuitState.HALF_OPEN:
                if self._half_open_calls < self.half_open_max_calls:
                    self._half_open_calls += 1
                    return True
                return False

            return False

    def record_success(self) -> None:
        """记录成功请求"""
        with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                # 半开状态下连续成功则恢复正常
                if self._success_count >= self.half_open_max_calls:
                    self._transition_to(CircuitState.CLOSED)
            elif self._state == CircuitState.CLOSED:
                self._failure_count = 0

    def record_failure(self) -> None:
        """记录失败请求"""
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = datetime.now()

            if self._state == CircuitState.HALF_OPEN:
                # 半开状态下失败立即熔断
                self._transition_to(CircuitState.OPEN)
            elif self._state == CircuitState.CLOSED:
                if self._failure_count >= self.failure_threshold:
                    self._transition_to(CircuitState.OPEN)

    def reset(self) -> None:
        """重置熔断器"""
        with self._lock:
            self._transition_to(CircuitState.CLOSED)
            self._last_failure_time = None

    def get_stats(self) -> dict:
        """获取熔断器统计信息"""
        with self._lock:
            return {
                'name': self.name,
                'state': self._state.value,
                'failure_count': self._failure_count,
                'success_count': self._success_count,
                'failure_threshold': self.failure_threshold,
                'recovery_timeout': self.recovery_timeout
            }


def retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    exceptions: tuple = (Exception,),
    on_retry: Optional[Callable] = None
):
    """
    重试装饰器

    支持指数退避和抖动，避免重试风暴。

    参数：
        max_attempts: 最大重试次数
        base_delay: 基础延迟时间（秒）
        max_delay: 最大延迟时间（秒）
        exponential_base: 指数基数
        jitter: 是否添加随机抖动
        exceptions: 触发重试的异常类型
        on_retry: 重试时的回调函数

    用法：
        @retry(max_attempts=3, exceptions=(ConnectionError, TimeoutError))
        def call_api():
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            import random

            last_exception = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(f"函数 {func.__name__} 重试 {attempt} 次后仍失败")
                        raise RetryError(
                            f"重试 {attempt} 次后失败: {str(e)}",
                            attempt,
                            e
                        )

                    # 计算延迟时间（指数退避）
                    delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)

                    # 添加抖动
                    if jitter:
                        delay = delay * (0.5 + random.random())

                    logger.warning(
                        f"函数 {func.__name__} 第 {attempt} 次失败: {str(e)}，"
                        f"{delay:.2f}秒后重试"
                    )

                    if on_retry:
                        on_retry(attempt, e)

                    time.sleep(delay)

            # 不应该到达这里
            raise last_exception

        return wrapper
    return decorator


def retry_async(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    exceptions: tuple = (Exception,),
    on_retry: Optional[Callable] = None
):
    """
    异步重试装饰器
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            import random
            import asyncio

            last_exception = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(f"异步函数 {func.__name__} 重试 {attempt} 次后仍失败")
                        raise RetryError(
                            f"重试 {attempt} 次后失败: {str(e)}",
                            attempt,
                            e
                        )

                    delay = min(base_delay * (exponential_base ** (attempt - 1)), max_delay)

                    if jitter:
                        delay = delay * (0.5 + random.random())

                    logger.warning(
                        f"异步函数 {func.__name__} 第 {attempt} 次失败: {str(e)}，"
                        f"{delay:.2f}秒后重试"
                    )

                    if on_retry:
                        on_retry(attempt, e)

                    await asyncio.sleep(delay)

            raise last_exception

        return wrapper
    return decorator


def circuit_protected(breaker: CircuitBreaker, fallback: Optional[Callable] = None):
    """
    熔断器保护装饰器

    参数：
        breaker: 熔断器实例
        fallback: 熔断时的降级函数

    用法：
        llm_breaker = CircuitBreaker("llm-api", failure_threshold=5)

        @circuit_protected(llm_breaker, fallback=lambda: "服务暂时不可用")
        def call_llm():
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            if not breaker.can_execute():
                logger.warning(f"熔断器 [{breaker.name}] 已打开，拒绝请求")
                if fallback:
                    return fallback(*args, **kwargs)
                raise Exception(f"服务 [{breaker.name}] 暂时不可用（熔断中）")

            try:
                result = func(*args, **kwargs)
                breaker.record_success()
                return result
            except Exception as e:
                breaker.record_failure()
                raise

        return wrapper
    return decorator


# ==================== 预定义的熔断器实例 ====================

# LLM API 熔断器
llm_breaker = CircuitBreaker("llm-api", failure_threshold=5, recovery_timeout=120)

# Embedding API 熔断器
embedding_breaker = CircuitBreaker("embedding-api", failure_threshold=5, recovery_timeout=60)

# 向量数据库熔断器
vector_store_breaker = CircuitBreaker("vector-store", failure_threshold=3, recovery_timeout=30)


# ==================== 用户友好的错误消息 ====================

ERROR_MESSAGES = {
    "connection_error": "网络连接失败，请检查网络后重试",
    "timeout_error": "请求超时，服务可能繁忙，请稍后重试",
    "rate_limit": "请求过于频繁，请稍等片刻后再试",
    "model_error": "模型服务暂时不可用，正在尝试恢复...",
    "embedding_error": "文本嵌入服务暂时不可用",
    "vector_db_error": "知识库服务暂时不可用",
    "unknown_error": "系统遇到未知错误，请联系管理员"
}


def get_user_friendly_error(error: Exception) -> str:
    """
    将技术异常转换为用户友好的错误消息

    参数：
        error: 原始异常对象

    返回：
        用户友好的错误消息字符串
    """
    error_type = type(error).__name__.lower()
    error_message = str(error).lower()

    # 根据异常类型匹配
    if "connection" in error_type or "connection" in error_message:
        return ERROR_MESSAGES["connection_error"]
    elif "timeout" in error_type or "timeout" in error_message:
        return ERROR_MESSAGES["timeout_error"]
    elif "rate" in error_message or "limit" in error_message:
        return ERROR_MESSAGES["rate_limit"]
    elif "model" in error_message:
        return ERROR_MESSAGES["model_error"]
    elif "embedding" in error_message:
        return ERROR_MESSAGES["embedding_error"]
    elif "vector" in error_message or "chroma" in error_message:
        return ERROR_MESSAGES["vector_db_error"]

    return ERROR_MESSAGES["unknown_error"]


# ==================== 全局异常处理器 ====================

def get_all_circuit_breaker_stats() -> List[dict]:
    """获取所有熔断器的状态"""
    return [
        llm_breaker.get_stats(),
        embedding_breaker.get_stats(),
        vector_store_breaker.get_stats()
    ]


def reset_all_circuit_breakers() -> None:
    """重置所有熔断器"""
    llm_breaker.reset()
    embedding_breaker.reset()
    vector_store_breaker.reset()
    logger.info("所有熔断器已重置")
