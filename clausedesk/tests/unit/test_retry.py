"""Unit tests for `with_retry` backoff and non-retryable errors."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.llm.errors import (
    LLMAuthError,
    LLMBadRequestError,
    LLMRateLimitError,
    LLMServerError,
)
from app.llm.retry import with_retry


async def test_retry_succeeds_first_attempt() -> None:
    """Return immediately when the factory succeeds on the first try."""

    async def coro_factory() -> str:
        return "ok"

    with patch("app.llm.retry.asyncio.sleep", new_callable=AsyncMock) as sleep:
        result = await with_retry(coro_factory)
        assert result == "ok"
        sleep.assert_not_called()


async def test_retry_succeeds_second_attempt() -> None:
    """Retry once after `LLMServerError` and return the later success."""
    calls = {"n": 0}

    async def coro_factory() -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            raise LLMServerError("500")
        return "ok"

    with patch("app.llm.retry.asyncio.sleep", new_callable=AsyncMock) as sleep:
        result = await with_retry(coro_factory)
        assert result == "ok"
        assert sleep.await_count == 1


async def test_retry_exhausts_attempts() -> None:
    """Raise after three `LLMRateLimitError`s and sleep twice."""

    async def coro_factory() -> str:
        raise LLMRateLimitError("429")

    with patch("app.llm.retry.asyncio.sleep", new_callable=AsyncMock) as sleep:
        with pytest.raises(LLMRateLimitError):
            await with_retry(coro_factory)
        assert sleep.await_count == 2


async def test_retry_does_not_retry_auth_error() -> None:
    """Propagate `LLMAuthError` without sleeping."""

    async def coro_factory() -> str:
        raise LLMAuthError("401")

    with patch("app.llm.retry.asyncio.sleep", new_callable=AsyncMock) as sleep:
        with pytest.raises(LLMAuthError):
            await with_retry(coro_factory)
        sleep.assert_not_called()


async def test_retry_does_not_retry_bad_request() -> None:
    """Propagate `LLMBadRequestError` without sleeping."""

    async def coro_factory() -> str:
        raise LLMBadRequestError("400")

    with patch("app.llm.retry.asyncio.sleep", new_callable=AsyncMock) as sleep:
        with pytest.raises(LLMBadRequestError):
            await with_retry(coro_factory)
        sleep.assert_not_called()
