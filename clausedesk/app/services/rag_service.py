"""W22 RAG query path retrieval layer.

This service owns the W22 RAG query path retrieval layer. It reads ONLY
``contract_chunks`` (W21 index) and never touches ``clauses`` (W19).

Callers pass ``query_vec`` (already embedded) instead of a raw query string —
embedding is the async LLM layer; retrieval is a pure DB query.

No FastAPI imports; no direct OpenAI/Groq imports.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.llm.base import LLMRequest, LLMResponse, Message
from app.llm.embeddings import get_embedding
from app.llm.factory import make_llm_provider
from app.llm.prompt_loader import load_prompt
from app.llm.retry import with_retry
from app.models import Contract, ContractChunk, PromptRun

logger = logging.getLogger(__name__)

_CITATION_RE = re.compile(r"\[(\d+)\]")
RAG_PROMPT_VERSION = "rag_answer_v1"
NO_RAG_PROMPT_VERSION = "rag_answer_v1_norag"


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
    user_id: int,
    k: int = 5,
    contract_id: int | None = None,
) -> list[RetrievedChunk]:
    """Return the k nearest ``contract_chunks`` by cosine distance.

    Uses the same pgvector pattern as ``scripts/retrieval_smoke.py``:
    ``ContractChunk.embedding.cosine_distance`` ordered ascending.

    Filters chunks by contract ownership (``Contract.user_id == user_id``).
    Covers both corpus-wide (``contract_id=None``) and contract-scoped
    (``contract_id=N``) — wrong-owner returns empty.

    Args:
        session: Open async database session.
        query_vec: Query embedding (already computed; 1536-dim).
        user_id: Owner whose contracts may be retrieved.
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
    stmt = (
        select(ContractChunk, distance_expr.label("distance"))
        .join(Contract, ContractChunk.contract_id == Contract.id)
        .where(Contract.user_id == user_id)
    )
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


def parse_citations(
    answer_text: str,
    chunks: list[RetrievedChunk],
) -> list[Citation]:
    """Map first-seen ``[n]`` markers in ``answer_text`` onto retrieved chunks.

    Out-of-range indexes are logged and dropped. Duplicate ``n`` values yield
    a single citation, ordered by first appearance.

    Args:
        answer_text: LLM answer possibly containing ``[n]`` markers.
        chunks: Retrieved chunks in prompt order (index ``n`` is ``chunks[n-1]``).

    Returns:
        Verified ``Citation`` rows for in-range markers.
    """
    citations: list[Citation] = []
    seen: set[int] = set()
    for match in _CITATION_RE.finditer(answer_text):
        n = int(match.group(1))
        if n in seen:
            continue
        seen.add(n)
        if 1 <= n <= len(chunks):
            chunk = chunks[n - 1]
            citations.append(
                Citation(
                    source=chunk.source,
                    contract_id=chunk.contract_id,
                    chunk_id=chunk.chunk_id,
                    chunk_index=chunk.chunk_index,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    similarity=chunk.similarity,
                )
            )
        else:
            logger.warning("LLM cited out-of-range [%d] (k=%d)", n, len(chunks))
    return citations


def _split_prompt(raw: str) -> tuple[str, str]:
    """Split a ``SYSTEM:`` / ``USER:`` prompt file into message bodies."""
    parts = raw.split("USER:", 1)
    system = parts[0].replace("SYSTEM:", "", 1).strip()
    user = parts[1].strip() if len(parts) == 2 else "{query}"
    return system, user


def _citation_to_dict(citation: Citation) -> dict[str, Any]:
    """Serialize a citation for ``PromptRun.parsed_json``."""
    return {
        "source": citation.source,
        "contract_id": citation.contract_id,
        "chunk_id": citation.chunk_id,
        "chunk_index": citation.chunk_index,
        "char_start": citation.char_start,
        "char_end": citation.char_end,
        "similarity": citation.similarity,
    }


async def _complete(
    system_prompt: str,
    user_message: str,
) -> tuple[LLMResponse, int]:
    """Call the configured LLM provider and return the response plus wall latency."""
    llm = make_llm_provider(get_settings())
    request = LLMRequest(
        messages=[
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_message),
        ],
        temperature=0.0,
        max_tokens=512,
    )
    started = time.perf_counter()
    response = await with_retry(lambda: llm.complete(request))
    latency_ms = int((time.perf_counter() - started) * 1000)
    return response, latency_ms


async def _persist_prompt_run(
    session: AsyncSession,
    *,
    response: LLMResponse | None = None,
    latency_ms: int,
    contract_id: int | None,
    user_id: int,
    prompt_version: str,
    parsed_json: dict[str, Any] | None = None,
    error: str | None = None,
) -> PromptRun:
    """Insert a ``PromptRun`` using the extraction-service field mapping."""
    settings = get_settings()
    if response is not None:
        provider = response.provider
        model = response.model
        raw_response = response.text
        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens
        cost_usd = response.usage.cost_usd
        request_id = response.request_id
    else:
        provider = settings.llm_provider
        model = (
            settings.groq_model
            if settings.llm_provider == "groq"
            else settings.openai_model
        )
        raw_response = None
        input_tokens = 0
        output_tokens = 0
        cost_usd = 0.0
        request_id = None
    prompt_run = PromptRun(
        contract_id=contract_id,
        user_id=user_id,
        provider=provider,
        model=model,
        prompt_version=prompt_version,
        raw_response=raw_response,
        parsed_json=parsed_json,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        request_id=request_id,
        error=error,
    )
    session.add(prompt_run)
    await session.commit()
    await session.refresh(prompt_run)
    return prompt_run


async def answer_with_rag(
    session: AsyncSession,
    query: str,
    user_id: int,
    k: int = 5,
    contract_id: int | None = None,
) -> RagAnswer:
    """Retrieve chunks, ground the LLM on them, and return verified citations.

    Args:
        session: Open async database session.
        query: User question (embedded before retrieval).
        user_id: Owner whose contracts may be retrieved.
        k: Maximum chunks to retrieve (1–10).
        contract_id: Optional contract scope; ``None`` searches the corpus.

    Returns:
        Answer, citations, and the persisted ``PromptRun`` id when the LLM ran.
    """
    query_vec = await get_embedding(query)
    chunks = await retrieve_chunks(session, query_vec, user_id, k=k, contract_id=contract_id)
    if not chunks:
        if contract_id is not None:
            return RagAnswer(
                answer="This contract has no chunk index.",
                citations=[],
                rag_enabled=True,
                prompt_run_id=None,
            )
        return RagAnswer(
            answer="No indexed chunks are available.",
            citations=[],
            rag_enabled=True,
            prompt_run_id=None,
        )

    chunks_block = "\n".join(f"[{i + 1}] {c.text}" for i, c in enumerate(chunks))
    raw_prompt = load_prompt(RAG_PROMPT_VERSION)
    system_prompt, user_template = _split_prompt(raw_prompt)
    user_message = user_template.format(query=query, chunks_block=chunks_block)

    started = time.perf_counter()
    try:
        response, latency_ms = await _complete(system_prompt, user_message)
    except Exception as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        await _persist_prompt_run(
            session,
            latency_ms=latency_ms,
            contract_id=contract_id,
            user_id=user_id,
            prompt_version=RAG_PROMPT_VERSION,
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    answer_text = response.text
    citations = parse_citations(answer_text, chunks)
    prompt_run = await _persist_prompt_run(
        session,
        response=response,
        latency_ms=latency_ms,
        contract_id=contract_id,
        user_id=user_id,
        prompt_version=RAG_PROMPT_VERSION,
        parsed_json={
            "answer": answer_text,
            "citations": [_citation_to_dict(c) for c in citations],
        },
    )
    return RagAnswer(
        answer=answer_text,
        citations=citations,
        rag_enabled=True,
        prompt_run_id=prompt_run.id,
    )


async def answer_without_rag(
    session: AsyncSession,
    query: str,
    user_id: int,
    contract_id: int | None = None,
) -> RagAnswer:
    """Answer from model knowledge only; persist a PromptRun with empty citations.

    Args:
        session: Open async database session.
        query: User question.
        user_id: Owner attributed on the PromptRun.
        contract_id: Optional contract id stored on the PromptRun (may be None).

    Returns:
        Answer with ``rag_enabled=False`` and empty citations.
    """
    raw_prompt = load_prompt(NO_RAG_PROMPT_VERSION)
    system_prompt, user_template = _split_prompt(raw_prompt)
    user_message = user_template.format(query=query)

    started = time.perf_counter()
    try:
        response, latency_ms = await _complete(system_prompt, user_message)
    except Exception as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        await _persist_prompt_run(
            session,
            latency_ms=latency_ms,
            contract_id=contract_id,
            user_id=user_id,
            prompt_version=NO_RAG_PROMPT_VERSION,
            error=f"{type(exc).__name__}: {exc}",
        )
        raise
    answer_text = response.text
    prompt_run = await _persist_prompt_run(
        session,
        response=response,
        latency_ms=latency_ms,
        contract_id=contract_id,
        user_id=user_id,
        prompt_version=NO_RAG_PROMPT_VERSION,
        parsed_json={"answer": answer_text, "citations": []},
    )
    return RagAnswer(
        answer=answer_text,
        citations=[],
        rag_enabled=False,
        prompt_run_id=prompt_run.id,
    )


async def answer(
    session: AsyncSession,
    query: str,
    user_id: int,
    k: int = 5,
    contract_id: int | None = None,
    rag: bool = True,
) -> RagAnswer:
    """Dispatch to the RAG or no-RAG answer path.

    Args:
        session: Open async database session.
        query: User question.
        user_id: Owner whose contracts may be retrieved when ``rag`` is true.
        k: Retrieval depth when ``rag`` is true.
        contract_id: Optional contract scope.
        rag: If true, ground on retrieved chunks; otherwise general knowledge.

    Returns:
        The ``RagAnswer`` from the selected path.
    """
    if rag:
        return await answer_with_rag(session, query, user_id=user_id, k=k, contract_id=contract_id)
    return await answer_without_rag(
        session, query, user_id=user_id, contract_id=contract_id
    )
