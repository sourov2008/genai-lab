"""Unit tests for Settings-backed Langfuse client construction."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.core.config import Settings
from app.llm.observability import langfuse_client


def test_langfuse_client_with_keys_passes_credentials() -> None:
    """When both keys are set, tracing is on and keys go to Langfuse()."""
    settings = Settings.model_construct(
        langfuse_public_key="pk-test",
        langfuse_secret_key="sk-test",
        langfuse_base_url="https://cloud.langfuse.com",
    )
    with patch("app.llm.observability.Langfuse") as mock_cls:
        mock_cls.return_value = MagicMock()
        client = langfuse_client(settings)
    mock_cls.assert_called_once_with(
        public_key="pk-test",
        secret_key="sk-test",
        base_url="https://cloud.langfuse.com",
        tracing_enabled=True,
    )
    assert client is mock_cls.return_value


def test_langfuse_client_without_keys_disables_tracing() -> None:
    """Missing keys disable tracing instead of relying on os.environ."""
    settings = Settings.model_construct(
        langfuse_public_key="",
        langfuse_secret_key="",
        langfuse_base_url="https://cloud.langfuse.com",
    )
    with patch("app.llm.observability.Langfuse") as mock_cls:
        mock_cls.return_value = MagicMock()
        langfuse_client(settings)
    mock_cls.assert_called_once_with(
        public_key=None,
        secret_key=None,
        base_url="https://cloud.langfuse.com",
        tracing_enabled=False,
    )
