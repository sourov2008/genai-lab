"""Langfuse client bound from application Settings, not process env."""

from __future__ import annotations

import logging

from langfuse import Langfuse

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


def langfuse_client(settings: Settings | None = None) -> Langfuse:
    """Return a Langfuse client configured from Settings.

    The OpenAI drop-in wrapper and ``get_client()`` otherwise read only
    ``os.environ``. Pydantic loads ``.env`` into Settings without exporting
    those values, so credentials must be passed here.

    Args:
        settings: Runtime config. Defaults to the process-wide ``get_settings()``.

    Returns:
        A Langfuse client. Tracing is off when either key is missing.
    """
    cfg = settings or get_settings()
    enabled = bool(cfg.langfuse_public_key and cfg.langfuse_secret_key)
    if enabled:
        logger.debug("Langfuse tracing enabled")
    else:
        logger.debug("Langfuse tracing disabled (keys not in Settings)")
    return Langfuse(
        public_key=cfg.langfuse_public_key or None,
        secret_key=cfg.langfuse_secret_key or None,
        base_url=cfg.langfuse_base_url or None,
        tracing_enabled=enabled,
    )
