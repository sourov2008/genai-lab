"""Score RAG eval results with an LLM-as-judge (faithfulness + relevance)."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.llm.base import LLMProvider, LLMRequest, Message
from app.llm.factory import make_llm_provider
from app.llm.prompt_loader import load_prompt
from app.models import ContractChunk, PromptRun


class JudgeScore(BaseModel):
    """Structured judge output: two 0–5 scores plus short reasoning."""

    faithfulness: int = Field(ge=0, le=5)
    relevance: int = Field(ge=0, le=5)
    faithfulness_reasoning: str = Field(max_length=500)
    relevance_reasoning: str = Field(max_length=500)


def _extract_citation_indices(answer_text: str) -> list[int]:
    """Return unique ``[n]`` citation indices in first-appearance order."""
    seen: set[int] = set()
    indices: list[int] = []
    for raw in re.findall(r"\[(\d+)\]", answer_text):
        n = int(raw)
        if n not in seen:
            seen.add(n)
            indices.append(n)
    return indices


def _build_chunks_block(
    citations: list[dict],
    chunk_texts: dict[int, str],
) -> str:
    """Format cited chunk bodies as ``[1] text`` lines for the judge prompt."""
    if not citations:
        return "(none — no citations)"
    lines: list[str] = []
    for i, citation in enumerate(citations):
        chunk_id = citation["chunk_id"]
        text = chunk_texts.get(chunk_id, "(text missing)")
        lines.append(f"[{i + 1}] {text}")
    return "\n".join(lines)


def _split_prompt(raw: str) -> tuple[str, str]:
    """Split a ``SYSTEM:`` / ``USER:`` prompt file into message bodies."""
    parts = raw.split("USER:", 1)
    system = parts[0].replace("SYSTEM:", "", 1).strip()
    user = parts[1].strip() if len(parts) == 2 else "{query}"
    return system, user


def _judge_response_format(settings_provider: str) -> dict:
    """Build OpenAI strict json_schema, or Groq json_object."""
    schema = JudgeScore.model_json_schema()
    schema["additionalProperties"] = False
    if settings_provider == "groq":
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "judge_score",
            "strict": True,
            "schema": schema,
        },
    }


def _parse_judge_text(raw: str) -> JudgeScore:
    """Validate judge JSON, stripping optional markdown fences."""
    text = raw.strip()
    if text.startswith("```json"):
        text = text.removeprefix("```json").strip()
        if text.endswith("```"):
            text = text.removesuffix("```").strip()
    return JudgeScore.model_validate_json(text)


def _mean_scores(pairs: list[tuple[int, int]]) -> dict:
    """Compute mean faithfulness/relevance for a list of (faith, rel) pairs."""
    n = len(pairs)
    if n == 0:
        return {"mean_faithfulness": None, "mean_relevance": None, "n": 0}
    faith = sum(item[0] for item in pairs) / n
    rel = sum(item[1] for item in pairs) / n
    return {
        "mean_faithfulness": round(faith, 3),
        "mean_relevance": round(rel, 3),
        "n": n,
    }


async def _fetch_chunk_texts(
    session: AsyncSession,
    chunk_ids: list[int],
) -> dict[int, str]:
    """Load ``ContractChunk.text`` keyed by id."""
    if not chunk_ids:
        return {}
    result = await session.execute(
        select(ContractChunk.id, ContractChunk.text).where(
            ContractChunk.id.in_(chunk_ids)
        )
    )
    rows = result.all()
    return {row.id: row.text for row in rows}


async def judge_one(
    session: AsyncSession,
    llm: LLMProvider,
    judge_prompt: str,
    query_meta: dict,
    mode_name: str,
    mode_data: dict,
    user_id: int | None,
) -> dict:
    """Judge one query/mode pair, persist a PromptRun, and return scores.

    Args:
        session: Open async database session.
        llm: Configured LLM provider.
        judge_prompt: Raw ``rag_judge_v1`` prompt file.
        query_meta: Golden-set row (query, expected type, contract_id).
        mode_name: ``rag`` or ``no_rag`` (unused in the prompt; for callers).
        mode_data: Harness output for that mode.
        user_id: Owner for PromptRun attribution (golden-set / harness root).

    Returns:
        Harness mode payload plus judge scores, or harness payload with
        ``skipped_error`` when the harness recorded an error.
    """
    del mode_name
    query = query_meta["query"]
    expected_clause_type = query_meta.get("expected_clause_type") or "(none)"
    if "error" in mode_data:
        return {**mode_data, "skipped_error": True}
    citations = mode_data.get("citations", [])
    chunk_ids = [c["chunk_id"] for c in citations]
    chunk_texts = await _fetch_chunk_texts(session, chunk_ids) if chunk_ids else {}
    chunks_block = _build_chunks_block(citations, chunk_texts)
    system_prompt, user_template = _split_prompt(judge_prompt)
    user_prompt = user_template.format(
        query=query,
        expected_clause_type=expected_clause_type,
        answer=mode_data.get("answer", ""),
        chunks_block=chunks_block,
    )
    settings = get_settings()
    request = LLMRequest(
        messages=[
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt),
        ],
        temperature=0.0,
        max_tokens=500,
        response_format=_judge_response_format(settings.llm_provider),
    )
    t0 = time.perf_counter()
    response = await llm.complete(request)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    score = _parse_judge_text(response.text)
    pr = PromptRun(
        contract_id=query_meta.get("contract_id"),
        user_id=query_meta.get("user_id", user_id),
        provider=response.provider,
        model=response.model,
        prompt_version="rag_judge_v1",
        raw_response=response.text,
        parsed_json=score.model_dump(),
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        cost_usd=response.usage.cost_usd,
        latency_ms=latency_ms,
        request_id=response.request_id if hasattr(response, "request_id") else None,
        error=None,
    )
    session.add(pr)
    await session.commit()
    return {
        **mode_data,
        "faithfulness": score.faithfulness,
        "relevance": score.relevance,
        "faithfulness_reasoning": score.faithfulness_reasoning,
        "relevance_reasoning": score.relevance_reasoning,
        "judge_prompt_run_id": pr.id,
    }


async def run_judge(
    source_path: str,
    output_path: str,
    limit: int | None = None,
) -> None:
    """Load harness JSON, judge each mode, write scored output and summary.

    Args:
        source_path: Path to ``evals/rag_eval_results.json``.
        output_path: Destination scored JSON path.
        limit: Optional cap on the number of source results.
    """
    source = json.loads(Path(source_path).read_text(encoding="utf-8"))
    results = source["results"]
    if limit is not None:
        results = results[:limit]
    print(f"Judging {len(results)} results from {source_path}")
    source_user_id = source.get("user_id")
    settings = get_settings()
    llm = make_llm_provider(settings)
    judge_prompt = load_prompt("rag_judge_v1")
    factory = get_session_factory()
    scored_results: list[dict] = []
    async with factory() as session:
        for r in results:
            print(f"  [{r['query_id']}] {r['query']}")
            r_with_scores = {
                "query_id": r["query_id"],
                "query": r["query"],
                "contract_id": r.get("contract_id"),
                "expected_clause_type": r.get("expected_clause_type"),
                "category": r.get("category"),
                "modes": {},
            }
            for mode_key in ("rag", "no_rag"):
                scores = await judge_one(
                    session,
                    llm,
                    judge_prompt,
                    r,
                    mode_key,
                    r["modes"][mode_key],
                    user_id=source_user_id,
                )
                r_with_scores["modes"][mode_key] = scores
            scored_results.append(r_with_scores)
    by_mode: dict[str, list[tuple[int, int]]] = {"rag": [], "no_rag": []}
    by_category: dict[str, dict[str, list[tuple[int, int]]]] = {}
    for row in scored_results:
        category = row.get("category") or "unknown"
        if category not in by_category:
            by_category[category] = {"rag": [], "no_rag": []}
        for mode_key in ("rag", "no_rag"):
            scores = row["modes"][mode_key]
            if scores.get("skipped_error"):
                continue
            pair = (scores["faithfulness"], scores["relevance"])
            by_mode[mode_key].append(pair)
            by_category[category][mode_key].append(pair)
    summary = {
        "by_mode": {
            mode_key: _mean_scores(pairs) for mode_key, pairs in by_mode.items()
        },
        "by_category": {
            category: {
                mode_key: _mean_scores(pairs)
                for mode_key, pairs in modes.items()
            }
            for category, modes in by_category.items()
        },
    }
    output = {
        "run_id": datetime.now(timezone.utc).isoformat(),
        "source_results_run_id": source["run_id"],
        "source_golden_set_version": source.get("golden_set_version"),
        "judge_prompt_version": "rag_judge_v1",
        "judge_model": settings.llm_provider,
        "scored_results": scored_results,
        "summary": summary,
    }
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(
        json.dumps(output, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote {output_path}")
    print(json.dumps(output["summary"], indent=2))


async def main() -> None:
    """Parse CLI args and run the judge over harness results."""
    parser = argparse.ArgumentParser(description="LLM-as-judge for RAG eval")
    parser.add_argument("--source", default="evals/rag_eval_results.json")
    parser.add_argument("--output", default="evals/rag_eval_scored.json")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    await run_judge(args.source, args.output, args.limit)


if __name__ == "__main__":
    asyncio.run(main())
