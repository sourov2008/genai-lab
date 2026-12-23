"""Smoke-test CUAD text cleaning on a stored contract."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models import Contract
from app.rag.cleaning import clean_contract_text, make_source_label


async def main() -> None:
    """Load one contract, clean its text, and print before/after stats."""
    factory = get_session_factory()
    async with factory() as session:
        result = await session.execute(select(Contract).limit(1))
        contract = result.scalar_one_or_none()

    if contract is None:
        print(
            "No contracts in the database. "
            "Seed CUAD first (python scripts/load_cuad.py --user-email <email>)."
        )
        return

    print(f"BEFORE chars: {len(contract.raw_text)}")
    print(f"BEFORE has form-feed: {'\f' in contract.raw_text}")
    print(f"BEFORE has 3+ spaces: {'   ' in contract.raw_text}")

    cleaned = clean_contract_text(contract.raw_text)

    print(f"AFTER chars: {len(cleaned)}")
    print(f"AFTER has form-feed: {'\f' in cleaned}")
    print(f"AFTER has 3+ spaces: {'   ' in cleaned}")
    print(f"source label: {make_source_label(contract)}")
    print(cleaned[:200])


if __name__ == "__main__":
    asyncio.run(main())
