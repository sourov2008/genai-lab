"""Unit tests for W22 RAG answer parsing and dispatch (mocks only)."""

from __future__ import annotations

from types import SimpleNamespace  # noqa: F401
from unittest.mock import AsyncMock, MagicMock, patch  # noqa: F401

import pytest

from app.services.rag_service import (
    Citation,
    RagAnswer,
    RetrievedChunk,
    answer,
    answer_with_rag,
    answer_without_rag,  # noqa: F401
    parse_citations,
    retrieve_chunks,  # noqa: F401
)

_QUERY_VEC: list[float] = [0.1] * 1536


def _chunk(**kw: object) -> RetrievedChunk:
    """Build a ``RetrievedChunk`` with defaults, overridden by ``kw``."""
    values: dict[str, object] = {
        "chunk_id": 1,
        "contract_id": 10,
        "chunk_index": 0,
        "source": "src.txt (#10)",
        "text": "chunk text",
        "char_start": 0,
        "char_end": 10,
        "similarity": 0.9,
    }
    values.update(kw)
    return RetrievedChunk(**values)  # type: ignore[arg-type]


def test_parse_citations_valid_and_dedup() -> None:
    """Duplicate ``[1]`` yields one citation; order follows first appearance."""
    chunks = [
        _chunk(chunk_id=11, chunk_index=0, source="a", text="term"),
        _chunk(chunk_id=12, chunk_index=1, source="b", text="liab"),
        _chunk(chunk_id=13, chunk_index=2, source="c", text="law"),
    ]
    citations = parse_citations("See [1] and again [1] plus [2].", chunks)

    assert len(citations) == 2
    assert isinstance(citations[0], Citation)
    assert isinstance(citations[1], Citation)
    assert citations[0].chunk_id == chunks[0].chunk_id
    assert citations[0].source == chunks[0].source
    assert citations[0].similarity == pytest.approx(chunks[0].similarity)
    assert citations[1].chunk_id == chunks[1].chunk_id
    assert citations[1].source == chunks[1].source


def test_parse_citations_out_of_range_dropped() -> None:
    """``[5]`` is dropped when only one chunk was retrieved."""
    chunks = [_chunk(chunk_id=1, chunk_index=0)]
    citations = parse_citations("Grounded in [1] but not [5].", chunks)

    assert len(citations) == 1
    assert citations[0].chunk_id == chunks[0].chunk_id
    assert citations[0].source == chunks[0].source


def test_parse_citations_no_markers_returns_empty() -> None:
    """Answers without ``[n]`` produce no citations."""
    chunks = [_chunk()]
    assert parse_citations("The governing law is Delaware.", chunks) == []


def test_parse_citations_adjacent_markers() -> None:
    """``[1][2]`` yields two citations in marker order."""
    chunks = [
        _chunk(chunk_id=1, chunk_index=0, source="one"),
        _chunk(chunk_id=2, chunk_index=1, source="two"),
    ]
    citations = parse_citations("Both apply [1][2].", chunks)

    assert len(citations) == 2
    assert citations[0].chunk_id == chunks[0].chunk_id
    assert citations[1].chunk_id == chunks[1].chunk_id


async def test_answer_with_rag_empty_chunks_contract_scoped_no_llm_call() -> None:
    """Contract-scoped empty retrieval skips LLM and PromptRun insert."""
    session = AsyncMock()
    session.execute = AsyncMock()
    with (
        patch(
            "app.services.rag_service.get_embedding",
            new_callable=AsyncMock,
            return_value=_QUERY_VEC,
        ),
        patch(
            "app.services.rag_service.retrieve_chunks",
            new_callable=AsyncMock,
            return_value=[],
        ),
    ):
        result = await answer_with_rag(session, "q", user_id=1, k=5, contract_id=7)

    assert result.answer == "This contract has no chunk index."
    assert result.citations == []
    assert result.rag_enabled is True
    assert result.prompt_run_id is None
    session.execute.assert_not_called()


async def test_answer_with_rag_empty_chunks_corpus_wide() -> None:
    """Corpus-wide empty retrieval returns the no-index message."""
    session = AsyncMock()
    session.execute = AsyncMock()
    with (
        patch(
            "app.services.rag_service.get_embedding",
            new_callable=AsyncMock,
            return_value=_QUERY_VEC,
        ),
        patch(
            "app.services.rag_service.retrieve_chunks",
            new_callable=AsyncMock,
            return_value=[],
        ),
    ):
        result = await answer_with_rag(session, "q", user_id=1, k=5, contract_id=None)

    assert result.answer == "No indexed chunks are available."
    assert result.citations == []
    assert result.rag_enabled is True
    assert result.prompt_run_id is None
    session.execute.assert_not_called()


async def test_answer_dispatcher_rag_true_routes_to_with_rag() -> None:
    """``rag=True`` calls ``answer_with_rag`` only."""
    session = AsyncMock()
    expected = RagAnswer(answer="x", rag_enabled=True)
    with (
        patch(
            "app.services.rag_service.answer_with_rag",
            new_callable=AsyncMock,
            return_value=expected,
        ) as with_rag,
        patch(
            "app.services.rag_service.answer_without_rag",
            new_callable=AsyncMock,
        ) as without_rag,
    ):
        result = await answer(session, "q", user_id=1, rag=True)

    assert result == expected
    with_rag.assert_awaited_once()
    without_rag.assert_not_called()


async def test_answer_dispatcher_rag_false_routes_to_without_rag() -> None:
    """``rag=False`` calls ``answer_without_rag`` only."""
    session = AsyncMock()
    expected = RagAnswer(answer="x", citations=[], rag_enabled=False)
    with (
        patch(
            "app.services.rag_service.answer_with_rag",
            new_callable=AsyncMock,
        ) as with_rag,
        patch(
            "app.services.rag_service.answer_without_rag",
            new_callable=AsyncMock,
            return_value=expected,
        ) as without_rag,
    ):
        result = await answer(session, "q", user_id=1, rag=False)

    assert result == expected
    without_rag.assert_awaited_once()
    with_rag.assert_not_called()
