"""OpenAI embeddings and cosine similarity helpers.

``get_embedding`` embeds one string. ``get_embeddings_batch`` embeds many
strings in chunks of ``batch_size``, preserving input order via each
response item's ``index``.
"""

from __future__ import annotations

import logging
import math

from openai import AsyncOpenAI

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def get_embedding(text: str) -> list[float]:
    """Return an embedding vector for `text`.

    Args:
        text: Input to embed.

    Returns:
        The first embedding from the OpenAI embeddings API.
    """
    settings = get_settings()
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.embeddings.create(
        input=text,
        model=settings.embedding_model,
    )
    logger.debug("Embedded text with model=%s", settings.embedding_model)
    return response.data[0].embedding


async def get_embeddings_batch(
    texts: list[str],
    batch_size: int = 100,
) -> list[list[float]]:
    """Return one embedding vector per input string, in input order.

    Args:
        texts: Strings to embed. Empty list skips the API.
        batch_size: Maximum strings per embeddings request.

    Returns:
        Vectors aligned with ``texts``. Each inner list is 1536-dim for
        ``text-embedding-3-small``.

    Raises:
        Exception: Propagated from the OpenAI SDK if a batch fails.
    """
    if not texts:
        return []

    settings = get_settings()
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        response = await client.embeddings.create(
            input=batch,
            model=settings.embedding_model,
        )
        by_index = {item.index: item.embedding for item in response.data}
        vectors.extend(by_index[i] for i in range(len(batch)))
        logger.debug(
            "Embedded batch start=%s size=%s model=%s",
            start,
            len(batch),
            settings.embedding_model,
        )
    return vectors


def cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    """Return cosine similarity of two equal-orientation vectors.

    Args:
        vec1: First embedding.
        vec2: Second embedding.

    Returns:
        Similarity in `[-1, 1]`, or `0.0` if either vector has zero magnitude.
    """
    dot_product = sum(a * b for a, b in zip(vec1, vec2, strict=False))
    mag1 = math.sqrt(sum(a * a for a in vec1))
    mag2 = math.sqrt(sum(b * b for b in vec2))
    if mag1 == 0.0 or mag2 == 0.0:
        return 0.0
    return dot_product / (mag1 * mag2)
