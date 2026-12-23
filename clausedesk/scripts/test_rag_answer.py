"""Smoke-test W22 RAG vs no-RAG answers for a fixed query."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import get_session_factory
from app.services.rag_service import answer_with_rag, answer_without_rag


async def main() -> None:
    """Run one RAG and one no-RAG ask against contract 1 and print results."""
    factory = get_session_factory()
    query = "What is the governing law?"
    async with factory() as session:
        # user_id=2: typical local CUAD owner of contract 1 after load_cuad.
        r1 = await answer_with_rag(session, query, user_id=2, k=5, contract_id=1)
        print("=== RAG mode | contract=1 ===")
        print(f"Answer: {r1.answer[:300]}")
        print(f"Citations ({len(r1.citations)}):")
        for c in r1.citations:
            print(
                f"  chunk={c.chunk_index} source={c.source[:80]} "
                f"chars=[{c.char_start}:{c.char_end}] sim={c.similarity:.3f}"
            )
        print(f"prompt_run_id: {r1.prompt_run_id}")

        r2 = await answer_without_rag(session, query, contract_id=1)
        print("=== No-RAG mode | contract=1 ===")
        print(f"Answer: {r2.answer[:300]}")
        print(f"Citations: {len(r2.citations)}")
        print(f"rag_enabled: {r2.rag_enabled}")
        print(f"prompt_run_id: {r2.prompt_run_id}")


if __name__ == "__main__":
    asyncio.run(main())
