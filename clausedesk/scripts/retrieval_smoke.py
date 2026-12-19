"""Smoke-test W21 chunk retrieval with cosine distance (read-only)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session_factory
from app.llm.embeddings import get_embedding
from app.models import ContractChunk

QUERIES = ["termination clause", "limitation of liability", "governing law"]


async def search_chunks(
    session: AsyncSession,
    query_vec: list[float],
    k: int = 5,
) -> list[dict]:
    """Return the k nearest ``contract_chunks`` by cosine distance.

    Matches W19 ``search_clauses_by_vector``: pgvector
    ``embedding.cosine_distance`` ascending, NULL embeddings excluded.

    Args:
        session: Open async session.
        query_vec: Query embedding (1536-dim).
        k: Maximum rows to return.

    Returns:
        Dicts with ``chunk_id``, ``contract_id``, ``chunk_index``,
        ``source``, ``text``, and ``similarity`` (``1.0 - distance``).
    """
    distance_expr = ContractChunk.embedding.cosine_distance(query_vec)
    result = await session.execute(
        select(ContractChunk, distance_expr.label("distance"))
        .where(ContractChunk.embedding.is_not(None))
        .order_by(distance_expr.asc())
        .limit(k)
    )
    hits: list[dict] = []
    for chunk, distance in result.all():
        hits.append(
            {
                "chunk_id": chunk.id,
                "contract_id": chunk.contract_id,
                "chunk_index": chunk.chunk_index,
                "source": chunk.source,
                "text": chunk.text,
                "similarity": 1.0 - float(distance),
            }
        )
    return hits


async def main() -> None:
    """Embed three fixed queries and print top-5 chunk hits."""
    factory = get_session_factory()
    async with factory() as session:
        for query in QUERIES:
            query_vec = await get_embedding(query)
            results = await search_chunks(session, query_vec, k=5)
            print(f"=== Query: {query!r} ===")
            if not results:
                print("  (no results)")
                continue
            for hit in results:
                preview = hit["text"].replace("\n", " ")[:200]
                print(
                    f"[{hit['similarity']:.3f}] {hit['source']} "
                    f"(contract={hit['contract_id']}, chunk={hit['chunk_index']})"
                )
                print(preview)


if __name__ == "__main__":
    asyncio.run(main())
