"""Ingest contract text into contract_chunks and backfill embeddings."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy import func, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import get_session_factory
from app.models import Contract, ContractChunk
from app.services.ingest_service import backfill_embeddings, ingest_contract_chunks


def _parse_args() -> argparse.Namespace:
    """Parse ingest CLI flags."""
    parser = argparse.ArgumentParser(
        description="Chunk CUAD contracts into contract_chunks (W21 index)."
    )
    parser.add_argument("--contract-id", type=int, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--skip-embed", action="store_true")
    parser.add_argument("--batch-size", type=int, default=100)
    return parser.parse_args()


async def main() -> None:
    """Load contracts, upsert chunks, optionally backfill embeddings."""
    args = _parse_args()
    factory = get_session_factory()
    async with factory() as session:
        # Contract.status is extraction-only; this script never writes it.
        stmt = select(Contract).order_by(Contract.id)
        if args.contract_id is not None:
            stmt = stmt.where(Contract.id == args.contract_id)
        if args.limit is not None:
            stmt = stmt.limit(args.limit)
        result = await session.execute(stmt)
        contracts = list(result.scalars().all())
        print(f"Processing {len(contracts)} contract(s)")

        total_chunks = 0
        failed = 0
        for contract in contracts:
            try:
                report = await ingest_contract_chunks(session, contract)
                print(
                    f"  contract {contract.id} ({contract.filename}): "
                    f"{report.chunks_upserted} chunks"
                )
                total_chunks += report.chunks_upserted
            except Exception as exc:
                await session.rollback()
                print(
                    f"  contract {contract.id} FAILED: {exc}",
                    file=sys.stderr,
                )
                failed += 1

        print(
            f"Ingest done: total_chunks={total_chunks}, contracts_failed={failed}"
        )

        if not args.skip_embed:
            print("Backfilling embeddings...")
            backfill = await backfill_embeddings(
                session, batch_size=args.batch_size
            )
            print(
                f"Backfill done: embedded={backfill.chunks_embedded}, "
                f"batches={backfill.batches}, failed={backfill.batches_failed}"
            )

        total = (
            await session.execute(select(func.count()).select_from(ContractChunk))
        ).scalar_one()
        null_emb = (
            await session.execute(
                select(func.count())
                .select_from(ContractChunk)
                .where(ContractChunk.embedding.is_(None))
            )
        ).scalar_one()
        print(f"DB state: {total} chunks total, {null_emb} with NULL embedding")


if __name__ == "__main__":
    asyncio.run(main())
