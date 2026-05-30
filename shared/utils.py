"""
Shared utility functions used across services.
"""

import time
import asyncio
from functools import wraps
from typing import Any, Callable, TypeVar

from shared.logger import get_logger

logger = get_logger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


def measure_latency(func: F) -> F:
    """
    Decorator that logs async function execution time in milliseconds.

    Usage:
        @measure_latency
        async def my_func(): ...
    """
    @wraps(func)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        result = await func(*args, **kwargs)
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.debug(
            "Function completed",
            extra={"function": func.__name__, "latency_ms": round(elapsed_ms, 2)},
        )
        return result

    return wrapper  # type: ignore[return-value]


async def retry_async(
    func: Callable,
    *args: Any,
    max_attempts: int = 3,
    delay_seconds: float = 1.0,
    backoff: float = 2.0,
    **kwargs: Any,
) -> Any:
    """
    Retry an async function with exponential back-off.

    Args:
        func: Async callable to retry.
        max_attempts: Maximum number of attempts.
        delay_seconds: Initial delay between retries.
        backoff: Multiplier applied to delay after each failure.
    """
    attempt = 0
    current_delay = delay_seconds

    while attempt < max_attempts:
        try:
            return await func(*args, **kwargs)
        except Exception as exc:
            attempt += 1
            if attempt >= max_attempts:
                logger.error(
                    "Max retry attempts reached",
                    extra={"function": func.__name__, "attempts": attempt, "error": str(exc)},
                )
                raise
            logger.warning(
                "Retrying after error",
                extra={
                    "function": func.__name__,
                    "attempt": attempt,
                    "next_delay_s": current_delay,
                    "error": str(exc),
                },
            )
            await asyncio.sleep(current_delay)
            current_delay *= backoff


def sanitize_phone_number(number: str) -> str:
    """Strip non-digit characters and return E.164-ish representation."""
    digits = "".join(c for c in number if c.isdigit() or c == "+")
    return digits or number


def truncate_text(text: str, max_chars: int = 500) -> str:
    """Truncate long text for log output."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "…"
