"""Read-only audit of contract_chunks after RAG ingest."""

from __future__ import annotations

import asyncio
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select

from app.db.session import get_session_factory
from app.models import Contract, ContractChunk


def _ok(condition: bool) -> str:
    """Return ``[OK]`` or ``[FAIL]`` for a hard check."""
    return "[OK]" if condition else "[FAIL]"


def _ok_or_flag(condition: bool) -> str:
    """Return ``[OK]`` or ``[FLAG]`` for a soft check."""
    return "[OK]" if condition else "[FLAG]"


async def main() -> None:
    """Print ingest health: counts, spans, tokens, coverage, and cost."""
    factory = get_session_factory()
    async with factory() as session:
        # Read-only: never writes Contract.status (Decision C) or clauses (Decision D).
        total_chunks = (
            await session.execute(select(func.count()).select_from(ContractChunk))
        ).scalar_one()
        if total_chunks == 0:
            print("No chunks found. Run scripts/ingest_chunks.py first.")
            return

        null_emb = (
            await session.execute(
                select(func.count())
                .select_from(ContractChunk)
                .where(ContractChunk.embedding.is_(None))
            )
        ).scalar_one()
        empty_text = (
            await session.execute(
                select(func.count())
                .select_from(ContractChunk)
                .where(func.length(ContractChunk.text) == 0)
            )
        ).scalar_one()
        span_violations = (
            await session.execute(
                select(func.count())
                .select_from(ContractChunk)
                .where(
                    func.length(ContractChunk.text)
                    != (ContractChunk.char_end - ContractChunk.char_start)
                )
            )
        ).scalar_one()

        min_tok, max_tok, avg_tok = (
            await session.execute(
                select(
                    func.min(ContractChunk.token_count),
                    func.max(ContractChunk.token_count),
                    func.avg(ContractChunk.token_count),
                )
            )
        ).one()
        avg_tok_f = float(avg_tok or 0)

        per_contract_rows = (
            await session.execute(
                select(ContractChunk.contract_id, func.count()).group_by(
                    ContractChunk.contract_id
                )
            )
        ).all()
        per_counts = [row[1] for row in per_contract_rows]
        min_cpc = min(per_counts)
        max_cpc = max(per_counts)
        median_cpc = statistics.median(per_counts)

        total_contracts = (
            await session.execute(select(func.count()).select_from(Contract))
        ).scalar_one()
        ingested_contracts = (
            await session.execute(
                select(func.count(ContractChunk.contract_id.distinct()))
            )
        ).scalar_one()

        total_tokens = (
            await session.execute(
                select(func.coalesce(func.sum(ContractChunk.token_count), 0))
            )
        ).scalar_one()
        cost_usd = int(total_tokens) / 1_000_000 * 0.02

        null_ok = null_emb == 0
        empty_ok = empty_text == 0
        span_ok = span_violations == 0
        token_ok = max_tok <= 512
        coverage_ok = ingested_contracts == total_contracts
        issues = sum(
            1
            for passed in (null_ok, empty_ok, span_ok, token_ok, coverage_ok)
            if not passed
        )
        result_line = (
            "ALL CHECKS PASSED"
            if issues == 0
            else f"FAILED: {issues} issue(s)"
        )

        print(
            "=== CONTRACT CHUNKS AUDIT ===\n"
            f"Total chunks: {total_chunks}\n"
            f"Null embeddings: {null_emb} {_ok(null_ok)}\n"
            f"Empty text chunks: {empty_text} {_ok(empty_ok)}\n"
            f"Span violations (length(text) != char_end - char_start): "
            f"{span_violations} {_ok(span_ok)}\n"
            f"Token distribution: min={min_tok}, avg={avg_tok_f:.0f}, max={max_tok} "
            f"{_ok_or_flag(token_ok)}\n"
            f"Chunks per contract: min={min_cpc}, median={median_cpc}, max={max_cpc}\n"
            f"Contracts with chunks: {ingested_contracts}/{total_contracts} "
            f"{_ok_or_flag(coverage_ok)}\n"
            f"Total tokens: {int(total_tokens):,}\n"
            f"Estimated embedding cost: ${cost_usd:.6f} "
            f"(text-embedding-3-small @ $0.02/1M)\n"
            f"=== RESULT: {result_line} ==="
        )


if __name__ == "__main__":
    asyncio.run(main())
