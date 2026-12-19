"""Unit tests for RAG ingest service (mocked session, no database)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.services.ingest_service import (
    BackfillResult,
    IngestResult,
    backfill_embeddings,
    ingest_contract_chunks,
    prepare_chunk_rows,
)

_ROW_KEYS = {
    "contract_id",
    "chunk_index",
    "text",
    "token_count",
    "char_start",
    "char_end",
    "source",
}


def test_prepare_chunk_rows_basic() -> None:
    """A long contract yields multiple rows with spans and no embedding key."""
    contract = SimpleNamespace(
        id=42,
        filename="test_contract.txt",
        raw_text="1. TERMINATION. " + "text " * 1000 + "\n\n" + "2. LIABILITY. " + "text " * 1000,
    )
    rows = prepare_chunk_rows(contract)
    assert len(rows) >= 2
    assert [row["chunk_index"] for row in rows] == list(range(len(rows)))
    for row in rows:
        assert set(row) == _ROW_KEYS
        assert row["contract_id"] == 42
        assert row["char_start"] < row["char_end"]
        assert row["token_count"] > 0
        assert row["source"].startswith("test_contract")
        assert "embedding" not in row


def test_prepare_chunk_rows_empty_text() -> None:
    """Empty raw_text produces no chunk rows."""
    contract = SimpleNamespace(id=42, filename="empty.txt", raw_text="")
    assert prepare_chunk_rows(contract) == []


def test_prepare_chunk_rows_whitespace_only() -> None:
    """Whitespace-only raw_text produces no chunk rows."""
    contract = SimpleNamespace(id=42, filename="ws.txt", raw_text="   \n\n\t  ")
    assert prepare_chunk_rows(contract) == []


def test_prepare_chunk_rows_source_label_format() -> None:
    """Source uses filename stem and the first eight id characters."""
    contract = SimpleNamespace(
        id=12345,
        filename="my contract.txt",
        raw_text="1. TERMINATION. " + "text " * 500,
    )
    rows = prepare_chunk_rows(contract)
    assert rows[0]["source"] == "my contract (#12345)"


async def test_ingest_contract_chunks_with_mock_session() -> None:
    """Non-empty text upserts rows and commits once."""
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    contract = SimpleNamespace(
        id=1,
        filename="c1.txt",
        raw_text="1. TERMINATION. " + "text " * 500,
    )
    result = await ingest_contract_chunks(session, contract)
    assert isinstance(result, IngestResult)
    assert result.contract_id == 1
    assert result.chunks_upserted > 0
    assert session.execute.called
    session.commit.assert_awaited_once()


async def test_ingest_contract_chunks_empty_contract_no_db_write() -> None:
    """Empty text skips execute and commit."""
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    contract = SimpleNamespace(id=1, filename="empty.txt", raw_text="")
    result = await ingest_contract_chunks(session, contract)
    assert result.chunks_upserted == 0
    session.execute.assert_not_called()
    session.commit.assert_not_called()


async def test_backfill_embeddings_no_null_rows() -> None:
    """No NULL-embedding rows yields a zero BackfillResult."""
    empty_result = SimpleNamespace(all=lambda: [])
    session = AsyncMock()
    session.execute = AsyncMock(return_value=empty_result)
    result = await backfill_embeddings(session, batch_size=10)
    assert isinstance(result, BackfillResult)
    assert result.chunks_embedded == 0
    assert result.batches == 0
    assert result.batches_failed == 0
