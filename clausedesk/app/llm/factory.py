"""Construct the configured `LLMProvider` from settings."""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.llm.fallback import FallbackProvider
from app.llm.groq_provider import GroqProvider
from app.llm.openai_provider import OpenAIProvider


def make_llm_provider(settings: Settings) -> LLMProvider:
    """Return the LLM provider named in settings.

    Args:
        settings: Application settings including provider and credentials.

    Returns:
        OpenAI (optionally wrapped with Groq fallback) or Groq alone.

    Raises:
        ValueError: If the provider name is not supported, or Groq is
            selected without ``GROQ_API_KEY``.
    """
    provider_name = settings.llm_provider.lower().strip()
    if provider_name == "groq":
        if not settings.groq_api_key:
            raise ValueError("LLM_PROVIDER=groq but GROQ_API_KEY is not set")
        return GroqProvider(
            settings.groq_api_key,
            settings.groq_model,
            settings.llm_timeout_s,
            pricing=settings.model_pricing.get(settings.groq_model),
        )
    if provider_name == "openai":
        primary = OpenAIProvider(
            settings.openai_api_key,
            settings.openai_model,
            settings.llm_timeout_s,
            pricing=settings.model_pricing.get(settings.openai_model),
            settings=settings,
        )
        if settings.groq_api_key:
            secondary = GroqProvider(
                settings.groq_api_key,
                settings.groq_model,
                settings.llm_timeout_s,
                pricing=settings.model_pricing.get(settings.groq_model),
            )
            return FallbackProvider(primary=primary, fallback=secondary)
        return primary
    raise ValueError(f"Unknown LLM_PROVIDER: {provider_name}")


def get_llm() -> LLMProvider:
    """Return the process LLM provider for FastAPI `Depends`."""
    return make_llm_provider(get_settings())
