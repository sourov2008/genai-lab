"""W22 RAG query path retrieval layer.

This service owns the W22 RAG query path retrieval layer. It reads ONLY
``contract_chunks`` (W21 index) and never touches ``clauses`` (W19).

Callers pass ``query_vec`` (already embedded) instead of a raw query string —
embedding is the async LLM layer; retrieval is a pure DB query.

No FastAPI imports; no direct OpenAI/Groq imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ContractChunk


@dataclass(frozen=True)
class RetrievedChunk:
    """One ``contract_chunks`` row ranked by cosine similarity to the query."""

    chunk_id: int
    contract_id: int
    chunk_index: int
    source: str
    text: str
    char_start: int
    char_end: int
    similarity: float


@dataclass(frozen=True)
class Citation:
    """Source span for a retrieved chunk used as an answer citation."""

    source: str
    contract_id: int
    chunk_id: int
    chunk_index: int
    char_start: int
    char_end: int
    similarity: float


@dataclass
class RagAnswer:
    """RAG answer payload (LLM fill-in is W22D2/D3)."""

    answer: str
    citations: list[Citation] = field(default_factory=list)
    rag_enabled: bool = True
    prompt_run_id: int | None = None


async def retrieve_chunks(
    session: AsyncSession,
    query_vec: list[float],
    k: int = 5,
    contract_id: int | None = None,
) -> list[RetrievedChunk]:
    """Return the k nearest ``contract_chunks`` by cosine distance.

    Uses the same pgvector pattern as ``scripts/retrieval_smoke.py``:
    ``ContractChunk.embedding.cosine_distance`` ordered ascending.

    Args:
        session: Open async database session.
        query_vec: Query embedding (already computed; 1536-dim).
        k: Maximum rows to return (1–10).
        contract_id: If set, restrict hits to that contract.

    Returns:
        Ranked ``RetrievedChunk`` rows. Empty list when nothing matches.

    Raises:
        ValueError: If ``k`` is outside 1–10 or ``query_vec`` is empty.
    """
    if k < 1 or k > 10:
        raise ValueError("k must be between 1 and 10")
    if not query_vec:
        raise ValueError("query_vec must not be empty")

    distance_expr = ContractChunk.embedding.cosine_distance(query_vec)
    stmt = select(ContractChunk, distance_expr.label("distance"))
    if contract_id is not None:
        stmt = stmt.where(ContractChunk.contract_id == contract_id)
    stmt = stmt.order_by(distance_expr.asc()).limit(k)

    result = await session.execute(stmt)
    hits: list[RetrievedChunk] = []
    for chunk, distance in result.all():
        hits.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                contract_id=chunk.contract_id,
                chunk_index=chunk.chunk_index,
                source=chunk.source,
                text=chunk.text,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                similarity=1.0 - float(distance),
            )
        )
    return hits
