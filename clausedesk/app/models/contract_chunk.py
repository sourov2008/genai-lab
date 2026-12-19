"""Contract-chunk ORM model for RAG ingest (W21)."""

from __future__ import annotations

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ContractChunk(Base):
    """One token-window chunk of a contract's ``raw_text``.

    Embeddings are nullable so ingest can persist chunks first and backfill
    vectors in a second pass. A failed embedding API call must not drop the
    row; retry uses ``uq_contract_chunk_idx``.
    """

    __tablename__ = "contract_chunks"
    __table_args__ = (
        UniqueConstraint("contract_id", "chunk_index", name="uq_contract_chunk_idx"),
        Index("ix_contract_chunks_contract_id", "contract_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    contract_id: Mapped[int] = mapped_column(
        ForeignKey("contracts.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536), nullable=True)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )
