"""Retry helper for LLM provider calls."""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

from app.llm.errors import (
    LLMRateLimitError,
    LLMServerError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def with_retry(
    coro_factory: Callable[[], Awaitable[T]],
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 8.0,
) -> T:
    """Execute coroutine factory with exponential backoff on retryable errors.

    Retries on: LLMRateLimitError (429), LLMServerError (5xx), LLMTimeoutError.
    Does NOT retry: LLMAuthError (401), LLMBadRequestError (400).

    Delay = min(base_delay * 2^attempt, max_delay), jittered uniformly
    between 0.5x and 1.0x of the nominal delay.

    Args:
        coro_factory: Zero-arg callable that returns an awaitable.
        max_attempts: Total tries including the first.
        base_delay: Seconds used as the exponential backoff base.
        max_delay: Cap on the nominal delay before jitter.

    Returns:
        The awaited result of ``coro_factory()``.
    """
    retryable = (LLMRateLimitError, LLMServerError, LLMTimeoutError)
    last_exc: Exception | None = None

    for attempt in range(max_attempts):
        try:
            return await coro_factory()
        except retryable as exc:
            last_exc = exc
            if attempt == max_attempts - 1:
                logger.error(
                    "with_retry exhausted (%d attempts): %s: %s",
                    max_attempts,
                    type(exc).__name__,
                    exc,
                )
                raise
            nominal = min(base_delay * (2**attempt), max_delay)
            delay = nominal * random.uniform(0.5, 1.0)
            logger.warning(
                "with_retry attempt %d/%d failed: %s; retrying in %.2fs",
                attempt + 1,
                max_attempts,
                type(exc).__name__,
                delay,
            )
            await asyncio.sleep(delay)

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("with_retry: no attempts configured")
