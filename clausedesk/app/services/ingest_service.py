"""RAG ingest into ``contract_chunks`` (W21 vector index only).

Status-orthogonal: this module NEVER touches ``Contract.status``. Extraction
lifecycle stays on the contract row; ingest writes chunks only.

Idempotency: upsert uses ``ON CONFLICT (contract_id, chunk_index) DO UPDATE``
on ``uq_contract_chunk_idx``. Re-ingest does not duplicate rows.

Embedding preservation: if upserted ``text`` is unchanged, keep the existing
``embedding``. If ``text`` changed, set ``embedding`` to NULL so
``backfill_embeddings`` re-embeds (the old vector would be the wrong signal).

Two indexes — do not mix: this module writes ONLY ``contract_chunks``
(W21). It never reads or writes ``clauses.embedding`` (W19).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import case, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.embeddings import get_embeddings_batch
from app.models import Contract, ContractChunk
from app.rag.chunking import DEFAULT_CHUNK_SIZE, DEFAULT_OVERLAP, chunk_text
from app.rag.cleaning import clean_contract_text, make_source_label

logger = logging.getLogger(__name__)


@dataclass
class IngestResult:
    """Outcome of upserting chunks for one contract."""

    contract_id: int
    chunks_upserted: int
    chunks_prepared: int


@dataclass
class BackfillResult:
    """Outcome of embedding NULL ``contract_chunks.embedding`` rows."""

    batches: int
    chunks_embedded: int
    batches_failed: int


def prepare_chunk_rows(contract: Contract) -> list[dict[str, Any]]:
    """Clean, chunk, and build upsert payloads for one contract.

    Does not hit the database or the embeddings API. Omits ``embedding``
    so the INSERT path leaves the column NULL for a later backfill.

    Args:
        contract: Row with ``id`` and ``raw_text`` (and ``filename`` for source).

    Returns:
        Dicts keyed by ``contract_id``, ``chunk_index``, ``text``,
        ``token_count``, ``char_start``, ``char_end``, ``source``.
        Empty ``raw_text`` (after cleaning) yields ``[]``.
    """
    cleaned = clean_contract_text(contract.raw_text)
    source = make_source_label(contract)
    chunks = chunk_text(cleaned, DEFAULT_CHUNK_SIZE, DEFAULT_OVERLAP)
    return [
        {
            "contract_id": contract.id,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
            "token_count": chunk.token_count,
            "char_start": chunk.char_start,
            "char_end": chunk.char_end,
            "source": source,
        }
        for chunk in chunks
    ]


async def ingest_contract_chunks(
    session: AsyncSession,
    contract: Contract,
) -> IngestResult:
    """Upsert cleaned chunks for ``contract`` into ``contract_chunks``.

    Args:
        session: Open async session (caller owns the engine).
        contract: Contract whose ``raw_text`` will be chunked.

    Returns:
        Counts of prepared and upserted rows. Does not change
        ``contract.status``.
    """
    rows = prepare_chunk_rows(contract)
    if not rows:
        return IngestResult(
            contract_id=contract.id,
            chunks_upserted=0,
            chunks_prepared=0,
        )

    stmt = pg_insert(ContractChunk).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_contract_chunk_idx",
        set_={
            "text": stmt.excluded.text,
            "token_count": stmt.excluded.token_count,
            "char_start": stmt.excluded.char_start,
            "char_end": stmt.excluded.char_end,
            "source": stmt.excluded.source,
            # Keep vector when text is unchanged; NULL it when text changed.
            "embedding": case(
                (ContractChunk.text == stmt.excluded.text, ContractChunk.embedding),
                else_=None,
            ),
        },
    )
    await session.execute(stmt)
    await session.commit()
    return IngestResult(
        contract_id=contract.id,
        chunks_upserted=len(rows),
        chunks_prepared=len(rows),
    )


async def backfill_embeddings(
    session: AsyncSession,
    batch_size: int = 100,
    contract_id: int | None = None,
) -> BackfillResult:
    """Embed ``contract_chunks`` rows whose ``embedding`` is still NULL.

    Loads ``id`` and ``text`` only, ordered by ``id``. A failed embeddings
    call or commit skips that batch and continues. Does not touch
    ``clauses.embedding`` or ``Contract.status``.

    Args:
        session: Open async session.
        batch_size: Chunks per embeddings request.
        contract_id: If set, only that contract's NULL embeddings.

    Returns:
        Successful batch counts, embedded row counts, and failed batches.
    """
    stmt = select(ContractChunk.id, ContractChunk.text).where(
        ContractChunk.embedding.is_(None)
    )
    if contract_id is not None:
        stmt = stmt.where(ContractChunk.contract_id == contract_id)
    stmt = stmt.order_by(ContractChunk.id)

    result = await session.execute(stmt)
    rows = list(result.all())
    if not rows:
        logger.info("No contract_chunks rows need embedding backfill")
        return BackfillResult(batches=0, chunks_embedded=0, batches_failed=0)

    batches = 0
    chunks_embedded = 0
    batches_failed = 0
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        texts = [row.text for row in batch]
        try:
            vectors = await get_embeddings_batch(texts, batch_size=batch_size)
        except Exception:
            logger.exception(
                "Embedding batch failed start=%s size=%s contract_id=%s",
                start,
                len(batch),
                contract_id,
            )
            batches_failed += 1
            continue
        for row, vec in zip(batch, vectors, strict=True):
            await session.execute(
                update(ContractChunk)
                .where(ContractChunk.id == row.id)
                .values(embedding=vec)
            )
        try:
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception(
                "Commit failed for embedding batch start=%s size=%s",
                start,
                len(batch),
            )
            batches_failed += 1
            continue
        batches += 1
        chunks_embedded += len(batch)
        logger.info(
            "Backfilled embeddings batch=%s embedded=%s",
            batches,
            chunks_embedded,
        )

    return BackfillResult(
        batches=batches,
        chunks_embedded=chunks_embedded,
        batches_failed=batches_failed,
    )
