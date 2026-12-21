"""Run the W23 RAG golden-set eval (RAG vs no-RAG) and write JSON results."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import get_session_factory
from app.models import PromptRun
from app.services import rag_service


def _rag_answer_to_dict(
    result: rag_service.RagAnswer,
    total_latency_ms: int,
) -> dict:
    """Serialize a `RagAnswer` plus wall-clock latency for the eval JSON."""
    return {
        "answer": result.answer,
        "citations": [
            {
                "source": c.source,
                "contract_id": c.contract_id,
                "chunk_id": c.chunk_id,
                "chunk_index": c.chunk_index,
                "char_start": c.char_start,
                "char_end": c.char_end,
                "similarity": c.similarity,
            }
            for c in result.citations
        ],
        "rag_enabled": result.rag_enabled,
        "prompt_run_id": result.prompt_run_id,
        "total_latency_ms": total_latency_ms,
    }


async def run_eval(
    golden_set_path: str,
    output_path: str,
    user_id: int,
    k: int,
    limit: int | None,
) -> None:
    """Run each golden query in RAG and no-RAG mode and write results.

    Args:
        golden_set_path: Path to `evals/rag_golden_set.yaml`.
        output_path: Destination JSON path.
        user_id: Contract owner used for retrieval.
        k: Retrieval depth for RAG mode.
        limit: Optional cap on the number of queries.
    """
    golden_set = yaml.safe_load(
        Path(golden_set_path).read_text(encoding="utf-8")
    )
    queries = golden_set["queries"]
    if limit is not None:
        queries = queries[:limit]
    print(f"Running {len(queries)} queries (user_id={user_id}, k={k})")
    factory = get_session_factory()
    results: list[dict] = []
    async with factory() as session:
        session: AsyncSession
        for q in queries:
            print(f"[{q['id']}] {q['query']}")
            t0 = time.perf_counter()
            try:
                rag_result = await rag_service.answer(
                    session,
                    query=q["query"],
                    user_id=user_id,
                    k=k,
                    contract_id=q.get("contract_id"),
                    rag=True,
                )
                rag_elapsed_ms = int((time.perf_counter() - t0) * 1000)
                rag_entry: dict = _rag_answer_to_dict(rag_result, rag_elapsed_ms)
            except Exception as e:
                rag_entry = {"error": f"{type(e).__name__}: {e}"}
            t0 = time.perf_counter()
            try:
                norag_result = await rag_service.answer(
                    session,
                    query=q["query"],
                    user_id=user_id,
                    k=k,
                    contract_id=q.get("contract_id"),
                    rag=False,
                )
                norag_elapsed_ms = int((time.perf_counter() - t0) * 1000)
                norag_entry: dict = _rag_answer_to_dict(
                    norag_result, norag_elapsed_ms
                )
            except Exception as e:
                norag_entry = {"error": f"{type(e).__name__}: {e}"}
            results.append(
                {
                    "query_id": q["id"],
                    "query": q["query"],
                    "contract_id": q.get("contract_id"),
                    "expected_clause_type": q.get("expected_clause_type"),
                    "category": q.get("category"),
                    "modes": {"rag": rag_entry, "no_rag": norag_entry},
                }
            )
    async with factory() as session:
        session: AsyncSession
        for r in results:
            for mode_key in ("rag", "no_rag"):
                pr_id = r["modes"][mode_key].get("prompt_run_id")
                if pr_id:
                    pr = await session.get(PromptRun, pr_id)
                    if pr:
                        r["modes"][mode_key]["llm_latency_ms"] = pr.latency_ms
                        r["modes"][mode_key]["cost_usd"] = (
                            float(pr.cost_usd) if pr.cost_usd is not None else None
                        )
                        r["modes"][mode_key]["input_tokens"] = pr.input_tokens
                        r["modes"][mode_key]["output_tokens"] = pr.output_tokens
    output = {
        "run_id": datetime.now(timezone.utc).isoformat(),
        "golden_set_version": golden_set.get("version", "1.0"),
        "user_id": user_id,
        "k": k,
        "total_queries": len(results),
        "results": results,
    }
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(
        json.dumps(output, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote {output_path} ({len(results)} queries)")


async def main() -> None:
    """Parse CLI args and run the golden-set eval."""
    parser = argparse.ArgumentParser(description="Run W23 RAG golden-set eval")
    parser.add_argument(
        "--golden-set",
        default="evals/rag_golden_set.yaml",
    )
    parser.add_argument(
        "--output",
        default="evals/rag_eval_results.json",
    )
    parser.add_argument("--user-id", type=int, default=2)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    await run_eval(
        args.golden_set,
        args.output,
        args.user_id,
        args.k,
        args.limit,
    )


if __name__ == "__main__":
    asyncio.run(main())
