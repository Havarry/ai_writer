"""重试装饰器：固定退避序列，最后一次失败原样抛出。"""
import functools
import time
from typing import Tuple, Type


def retry(
    max_attempts: int = 3,
    backoff: Tuple[int, ...] = (2, 4, 8),
    retryable_errors: Tuple[Type[Exception], ...] = (Exception,),
):
    """重试 `max_attempts` 次，第 n 次失败后 sleep `backoff[n]`（越界取最后一项）。

    只有 `retryable_errors` 里的异常会重试，其余直接向上抛。
    """
    if max_attempts < 1:
        raise ValueError(f"max_attempts must be >= 1, got {max_attempts}")
    if not backoff:
        raise ValueError("backoff must not be empty")

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_err = None
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except retryable_errors as e:
                    last_err = e
                    if attempt < max_attempts - 1:
                        time.sleep(backoff[min(attempt, len(backoff) - 1)])
            raise last_err
        return wrapper
    return decorator
