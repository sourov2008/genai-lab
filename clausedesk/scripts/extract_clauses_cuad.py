"""Extract v1 clauses for CUAD contracts (ids 1–50); skip rows that already have clauses."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.llm.factory import make_llm_provider
from app.models import Clause, Contract
from app.services.extraction_service import extract_clauses_from_contract


async def main() -> None:
    """Run extraction on CUAD contracts that do not yet have clause rows."""
    settings = get_settings()
    llm = make_llm_provider(settings)
    factory = get_session_factory()
    async with factory() as session:
        contracts = (
            await session.execute(
                select(Contract).where(Contract.id <= 50).order_by(Contract.id)
            )
        ).scalars().all()
        print(f"Processing {len(contracts)} CUAD contracts")
        extracted_total = 0
        skipped = 0
        failed = 0
        for contract in contracts:
            existing = (
                await session.execute(
                    select(func.count())
                    .select_from(Clause)
                    .where(Clause.contract_id == contract.id)
                )
            ).scalar_one()
            if existing > 0:
                print(
                    f"  contract {contract.id} ({contract.filename}): "
                    f"{existing} existing clauses, skipping"
                )
                skipped += 1
                continue
            try:
                clauses = await extract_clauses_from_contract(session, contract, llm)
                extracted_total += len(clauses)
                print(
                    f"  contract {contract.id} ({contract.filename}): "
                    f"{len(clauses)} clauses"
                )
            except Exception as e:
                await session.rollback()
                failed += 1
                print(
                    f"  contract {contract.id} ({contract.filename}) FAILED: "
                    f"{type(e).__name__}: {e}",
                    file=sys.stderr,
                )
                continue
        print(
            f"Extraction done: {extracted_total} clauses extracted, "
            f"{skipped} skipped, {failed} failed"
        )
        total = (
            await session.execute(select(func.count()).select_from(Clause))
        ).scalar_one()
        embedded = (
            await session.execute(
                select(func.count())
                .select_from(Clause)
                .where(Clause.embedding.is_not(None))
            )
        ).scalar_one()
        print(
            f"DB state: {total} clauses total, {embedded} embedded, "
            f"{total - embedded} NULL embedding"
        )


if __name__ == "__main__":
    asyncio.run(main())
