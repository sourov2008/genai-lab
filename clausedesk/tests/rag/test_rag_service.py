"""Unit tests for W22 RAG retrieval (mocked session, no database)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.rag_service import (
    Citation,
    RagAnswer,
    RetrievedChunk,
    retrieve_chunks,
)

_QUERY_VEC: list[float] = [0.1] * 1536


def _fake_chunk(
    id: int,
    contract_id: int,
    chunk_index: int,
    source: str,
    text: str,
    char_start: int,
    char_end: int,
) -> SimpleNamespace:
    """Build a chunk-like object with the attributes ``retrieve_chunks`` reads."""
    return SimpleNamespace(
        id=id,
        contract_id=contract_id,
        chunk_index=chunk_index,
        source=source,
        text=text,
        char_start=char_start,
        char_end=char_end,
    )


def _stmt_sql(session: AsyncMock) -> str:
    """Compile the Select passed to ``session.execute`` as a SQL string."""
    stmt = session.execute.call_args.args[0]
    return str(stmt.compile(compile_kwargs={"literal_binds": False}))


async def test_retrieve_chunks_maps_rows_to_dataclasses() -> None:
    """Distance rows map to ``RetrievedChunk`` with ``1.0 - distance`` similarity."""
    chunk1 = _fake_chunk(1, 10, 0, "c1.txt (#10)", "termination text", 0, 16)
    chunk2 = _fake_chunk(2, 10, 1, "c1.txt (#10)", "liability text", 16, 30)
    fake_result = MagicMock()
    fake_result.all.return_value = [(chunk1, 0.15), (chunk2, 0.45)]
    session = AsyncMock()
    session.execute.return_value = fake_result

    results = await retrieve_chunks(session, query_vec=_QUERY_VEC, user_id=1, k=5)

    assert len(results) == 2
    assert isinstance(results[0], RetrievedChunk)
    assert isinstance(results[1], RetrievedChunk)
    assert results[0].similarity == pytest.approx(0.85)
    assert results[1].similarity == pytest.approx(0.55)
    assert results[0].chunk_id == chunk1.id
    assert results[0].contract_id == chunk1.contract_id
    assert results[0].chunk_index == chunk1.chunk_index
    assert results[0].source == chunk1.source
    assert results[0].text == chunk1.text
    assert results[0].char_start == chunk1.char_start
    assert results[0].char_end == chunk1.char_end
    assert results[1].chunk_id == chunk2.id
    assert results[1].source == chunk2.source


async def test_retrieve_chunks_empty_result_returns_empty_list() -> None:
    """No rows from the session yields an empty list."""
    fake_result = MagicMock()
    fake_result.all.return_value = []
    session = AsyncMock()
    session.execute.return_value = fake_result

    results = await retrieve_chunks(session, query_vec=_QUERY_VEC, user_id=1)

    assert results == []


async def test_retrieve_chunks_contract_id_filter_in_stmt() -> None:
    """Passing ``contract_id`` adds a WHERE on ``contract_chunks.contract_id``."""
    fake_result_empty = MagicMock()
    fake_result_empty.all.return_value = []
    session = AsyncMock()
    session.execute = AsyncMock(return_value=fake_result_empty)

    await retrieve_chunks(session, query_vec=_QUERY_VEC, user_id=1, k=3, contract_id=7)

    sql = _stmt_sql(session)
    assert "contracts.user_id =" in sql
    assert "contract_chunks.contract_id =" in sql
    assert "LIMIT" in sql


async def test_retrieve_chunks_no_contract_id_filter_omits_where() -> None:
    """``contract_id=None`` does not filter on ``contract_chunks.contract_id``."""
    fake_result_empty = MagicMock()
    fake_result_empty.all.return_value = []
    session = AsyncMock()
    session.execute = AsyncMock(return_value=fake_result_empty)

    await retrieve_chunks(session, query_vec=_QUERY_VEC, user_id=1, k=3, contract_id=None)

    sql = _stmt_sql(session)
    assert "contracts.user_id =" in sql
    # JOIN ON uses ``contract_chunks.contract_id = contracts.id``; the WHERE
    # must not also filter by contract id when ``contract_id`` is None.
    where_sql = sql.split("WHERE", 1)[1] if "WHERE" in sql else ""
    assert "contract_chunks.contract_id =" not in where_sql


async def test_retrieve_chunks_user_id_filter_in_stmt() -> None:
    """``user_id`` always joins ``contracts`` and filters ``contracts.user_id``."""
    fake_result_empty = MagicMock()
    fake_result_empty.all.return_value = []
    session = AsyncMock()
    session.execute = AsyncMock(return_value=fake_result_empty)

    await retrieve_chunks(session, query_vec=_QUERY_VEC, user_id=42, k=3)

    stmt = session.execute.call_args.args[0]
    sql = str(stmt.compile(compile_kwargs={"literal_binds": False}))
    assert "contracts.user_id =" in sql
    # literal_binds=False binds user_id as a parameter, so "42" is not inlined.


async def test_retrieve_chunks_k_out_of_bounds_raises() -> None:
    """``k`` outside 1–10 raises ``ValueError`` before any query."""
    session = AsyncMock()
    for k in (0, -1, 11):
        with pytest.raises(ValueError):
            await retrieve_chunks(session, query_vec=_QUERY_VEC, user_id=1, k=k)
    session.execute.assert_not_called()


async def test_retrieve_chunks_empty_query_vec_raises() -> None:
    """Empty ``query_vec`` raises ``ValueError``."""
    session = AsyncMock()
    with pytest.raises(ValueError):
        await retrieve_chunks(session, query_vec=[], user_id=1)
    session.execute.assert_not_called()


def test_dataclasses_shape() -> None:
    """RetrievedChunk/Citation are frozen; RagAnswer defaults are empty/enabled."""
    chunk = RetrievedChunk(
        chunk_id=1,
        contract_id=2,
        chunk_index=0,
        source="src",
        text="text",
        char_start=0,
        char_end=4,
        similarity=0.9,
    )
    citation = Citation(
        source="src",
        contract_id=2,
        chunk_id=1,
        chunk_index=0,
        char_start=0,
        char_end=4,
        similarity=0.9,
    )
    with pytest.raises((FrozenInstanceError, AttributeError)):
        chunk.similarity = 0.1  # type: ignore[misc]
    with pytest.raises((FrozenInstanceError, AttributeError)):
        citation.similarity = 0.1  # type: ignore[misc]

    answer = RagAnswer(answer="x")
    assert answer.citations == []
    assert answer.rag_enabled is True
    assert answer.prompt_run_id is None
