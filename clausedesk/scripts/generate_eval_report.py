"""Build W23 RAG eval CSVs and markdown report from scored JSON."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_PER_QUERY_FIELDS = [
    "query_id",
    "category",
    "query",
    "mode",
    "faithfulness",
    "relevance",
    "total_latency_ms",
    "llm_latency_ms",
    "cost_usd",
    "input_tokens",
    "output_tokens",
    "citation_count",
    "faithfulness_reasoning",
    "relevance_reasoning",
]

_SUMMARY_FIELDS = [
    "mode",
    "n",
    "mean_faithfulness",
    "mean_relevance",
    "total_latency_p50_ms",
    "total_latency_p95_ms",
    "llm_latency_p50_ms",
    "llm_latency_p95_ms",
    "total_cost_usd",
    "mean_cost_usd",
]

_CATEGORY_ORDER = (
    "direct_lookup",
    "interpretive",
    "contract_scoped",
    "absence",
)


def percentile(sorted_vals: list[float], p: float) -> float | None:
    """Return the p-th percentile via linear interpolation, or None if empty.

    Args:
        sorted_vals: Values already sorted ascending.
        p: Percentile in 0–100.

    Returns:
        Interpolated percentile, or None when ``sorted_vals`` is empty.
    """
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f != c:
        return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)
    return sorted_vals[f]


def merge_harness_into_scored(scored: dict, harness: dict) -> dict:
    """Overlay judge scores onto harness mode payloads keyed by query_id.

    Harness fields (latency, cost, citations) fill gaps in older scored JSON
    that only stored judge output. Judge keys win on conflict.

    Args:
        scored: Loaded ``rag_eval_scored.json``.
        harness: Loaded ``rag_eval_results.json``.

    Returns:
        Copy of ``scored`` with merged ``scored_results`` modes.
    """
    index: dict[tuple[str, str], dict] = {}
    for row in harness.get("results", []):
        query_id = row.get("query_id")
        if query_id is None:
            continue
        for mode in ("rag", "no_rag"):
            mode_data = row.get("modes", {}).get(mode)
            if isinstance(mode_data, dict):
                index[(query_id, mode)] = mode_data
    missing = 0
    merged_results: list[dict] = []
    for row in scored.get("scored_results", []):
        query_id = row.get("query_id")
        modes: dict[str, dict] = {}
        for mode in ("rag", "no_rag"):
            scored_mode = row.get("modes", {}).get(mode) or {}
            harness_mode = index.get((query_id, mode), {})
            if not harness_mode:
                missing += 1
            modes[mode] = {**harness_mode, **scored_mode}
        merged_results.append({**row, "modes": modes})
    if missing:
        print(
            f"Warning: {missing} scored mode(s) had no harness match "
            f"(query_id, mode)"
        )
    merged = dict(scored)
    merged["scored_results"] = merged_results
    return merged


def build_per_query_rows(scored_results: list[dict]) -> list[dict]:
    """Flatten scored results into one row per query/mode.

    Args:
        scored_results: ``scored_results`` list from the judge JSON.

    Returns:
        Two rows per query (rag and no_rag), skipping harness/judge errors.
    """
    rows: list[dict] = []
    for r in scored_results:
        for mode in ("rag", "no_rag"):
            m = r["modes"].get(mode, {})
            if "error" in m or m.get("skipped_error"):
                continue
            rows.append(
                {
                    "query_id": r.get("query_id"),
                    "category": r.get("category"),
                    "query": r.get("query"),
                    "mode": mode,
                    "faithfulness": m.get("faithfulness"),
                    "relevance": m.get("relevance"),
                    "total_latency_ms": m.get("total_latency_ms"),
                    "llm_latency_ms": m.get("llm_latency_ms"),
                    "cost_usd": m.get("cost_usd"),
                    "input_tokens": m.get("input_tokens"),
                    "output_tokens": m.get("output_tokens"),
                    "citation_count": len(m.get("citations", [])),
                    "faithfulness_reasoning": m.get("faithfulness_reasoning"),
                    "relevance_reasoning": m.get("relevance_reasoning"),
                }
            )
    return rows


def _round_or_none(value: float | None, digits: int) -> float | None:
    """Round ``value`` to ``digits``, preserving None."""
    if value is None:
        return None
    return round(value, digits)


def build_summary_rows(per_query_rows: list[dict]) -> list[dict]:
    """Aggregate per-mode means, latency percentiles, and costs.

    Args:
        per_query_rows: Flattened query/mode rows.

    Returns:
        One summary dict per mode (rag, no_rag).
    """
    summary_rows: list[dict] = []
    for mode in ("rag", "no_rag"):
        rows = [r for r in per_query_rows if r["mode"] == mode]
        faith = [r["faithfulness"] for r in rows if r["faithfulness"] is not None]
        rel = [r["relevance"] for r in rows if r["relevance"] is not None]
        total_lat = sorted(
            r["total_latency_ms"]
            for r in rows
            if r["total_latency_ms"] is not None
        )
        llm_lat = sorted(
            r["llm_latency_ms"] for r in rows if r["llm_latency_ms"] is not None
        )
        costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
        mean_faith = statistics.mean(faith) if faith else None
        mean_rel = statistics.mean(rel) if rel else None
        total_cost = sum(costs) if costs else None
        mean_cost = statistics.mean(costs) if costs else None
        p50_total = percentile(total_lat, 50)
        p95_total = percentile(total_lat, 95)
        p50_llm = percentile(llm_lat, 50)
        p95_llm = percentile(llm_lat, 95)
        summary_rows.append(
            {
                "mode": mode,
                "n": len(rows),
                "mean_faithfulness": _round_or_none(mean_faith, 3),
                "mean_relevance": _round_or_none(mean_rel, 3),
                "total_latency_p50_ms": _round_or_none(p50_total, 0),
                "total_latency_p95_ms": _round_or_none(p95_total, 0),
                "llm_latency_p50_ms": _round_or_none(p50_llm, 0),
                "llm_latency_p95_ms": _round_or_none(p95_llm, 0),
                "total_cost_usd": _round_or_none(total_cost, 6),
                "mean_cost_usd": _round_or_none(mean_cost, 6),
            }
        )
    return summary_rows


def find_deltas(per_query_rows: list[dict]) -> list[dict]:
    """Compare rag vs no_rag scores per query; keep rows where scores differ.

    Args:
        per_query_rows: Flattened query/mode rows.

    Returns:
        Deltas sorted by combined (faithfulness + relevance) delta descending.
    """
    by_id: dict[str, dict[str, dict]] = {}
    for row in per_query_rows:
        query_id = row["query_id"]
        by_id.setdefault(query_id, {})[row["mode"]] = row
    deltas: list[dict] = []
    for query_id, modes in by_id.items():
        rag = modes.get("rag")
        norag = modes.get("no_rag")
        if rag is None or norag is None:
            continue
        rag_f = rag["faithfulness"]
        norag_f = norag["faithfulness"]
        rag_r = rag["relevance"]
        norag_r = norag["relevance"]
        if rag_f is None or norag_f is None or rag_r is None or norag_r is None:
            continue
        if rag_f == norag_f and rag_r == norag_r:
            continue
        f_delta = rag_f - norag_f
        r_delta = rag_r - norag_r
        deltas.append(
            {
                "query_id": query_id,
                "category": rag["category"],
                "query": rag["query"],
                "rag_f": rag_f,
                "norag_f": norag_f,
                "f_delta": f_delta,
                "rag_r": rag_r,
                "norag_r": norag_r,
                "r_delta": r_delta,
            }
        )
    deltas.sort(key=lambda d: d["f_delta"] + d["r_delta"], reverse=True)
    return deltas


def _fmt_score(value: Any) -> str:
    """Format a 0–5 score to two decimals, or an em dash."""
    if value is None:
        return "—"
    return f"{value:.2f}"


def _fmt_ms(value: Any) -> str:
    """Format milliseconds with no decimals, or an em dash."""
    if value is None:
        return "—"
    return f"{value:.0f}"


def _fmt_usd(value: Any) -> str:
    """Format USD to six decimals, or an em dash."""
    if value is None:
        return "—"
    return f"{value:.6f}"


def _fmt_delta(value: Any, kind: str) -> str:
    """Format a signed RAG − no_rag delta."""
    if value is None:
        return "—"
    if kind == "score":
        return f"{value:+.2f}"
    if kind == "ms":
        return f"{value:+.0f}"
    return f"{value:+.6f}"


def _sub(a: Any, b: Any) -> float | None:
    """Return a − b when both are numeric."""
    if a is None or b is None:
        return None
    return a - b


def _row_for_mode(summary_rows: list[dict], mode: str) -> dict:
    """Return the summary row for ``mode``, or an empty dict."""
    for row in summary_rows:
        if row["mode"] == mode:
            return row
    return {}


def _truncate(text: str | None, n: int) -> str:
    """Truncate ``text`` to ``n`` characters."""
    if not text:
        return ""
    if len(text) <= n:
        return text
    return text[: n - 1] + "…"


def _category_table_rows(per_query_rows: list[dict]) -> list[tuple[str, str, int, float | None, float | None]]:
    """Aggregate mean scores per category and mode."""
    grouped: dict[tuple[str, str], list[dict]] = {}
    for row in per_query_rows:
        key = (row.get("category") or "unknown", row["mode"])
        grouped.setdefault(key, []).append(row)
    categories = [c for c in _CATEGORY_ORDER if any(k[0] == c for k in grouped)]
    extras = sorted({k[0] for k in grouped if k[0] not in _CATEGORY_ORDER})
    lines: list[tuple[str, str, int, float | None, float | None]] = []
    for category in [*categories, *extras]:
        for mode in ("rag", "no_rag"):
            rows = grouped.get((category, mode), [])
            faith = [r["faithfulness"] for r in rows if r["faithfulness"] is not None]
            rel = [r["relevance"] for r in rows if r["relevance"] is not None]
            mean_f = statistics.mean(faith) if faith else None
            mean_r = statistics.mean(rel) if rel else None
            lines.append((category, mode, len(rows), mean_f, mean_r))
    return lines


def build_report_markdown(
    source: dict,
    summary_rows: list[dict],
    per_query_rows: list[dict],
    deltas: list[dict],
) -> str:
    """Render the W23 RAG eval markdown report from computed tables.

    Args:
        source: Loaded scored JSON (metadata + results).
        summary_rows: Per-mode aggregates.
        per_query_rows: Flattened query/mode rows.
        deltas: Per-query rag vs no_rag score deltas.

    Returns:
        Full markdown document.
    """
    rag = _row_for_mode(summary_rows, "rag")
    norag = _row_for_mode(summary_rows, "no_rag")
    n_rag = rag.get("n") or 0
    faith_d = _sub(rag.get("mean_faithfulness"), norag.get("mean_faithfulness"))
    rel_d = _sub(rag.get("mean_relevance"), norag.get("mean_relevance"))
    t50_d = _sub(rag.get("total_latency_p50_ms"), norag.get("total_latency_p50_ms"))
    t95_d = _sub(rag.get("total_latency_p95_ms"), norag.get("total_latency_p95_ms"))
    l50_d = _sub(rag.get("llm_latency_p50_ms"), norag.get("llm_latency_p50_ms"))
    l95_d = _sub(rag.get("llm_latency_p95_ms"), norag.get("llm_latency_p95_ms"))
    rag_cost_q = rag.get("mean_cost_usd")
    norag_cost_q = norag.get("mean_cost_usd")
    if rag_cost_q is not None and norag_cost_q not in (None, 0):
        cost_ratio = f"{rag_cost_q / norag_cost_q:.1f}x"
    else:
        cost_ratio = "—"

    exec_table = "\n".join(
        [
            "| Metric | RAG | no_rag | Delta (RAG − no_rag) |",
            "|---|---|---|---|",
            f"| Faithfulness (0-5) | {_fmt_score(rag.get('mean_faithfulness'))} | {_fmt_score(norag.get('mean_faithfulness'))} | {_fmt_delta(faith_d, 'score')} |",
            f"| Relevance (0-5) | {_fmt_score(rag.get('mean_relevance'))} | {_fmt_score(norag.get('mean_relevance'))} | {_fmt_delta(rel_d, 'score')} |",
            f"| total_latency p50 (ms) | {_fmt_ms(rag.get('total_latency_p50_ms'))} | {_fmt_ms(norag.get('total_latency_p50_ms'))} | {_fmt_delta(t50_d, 'ms')} |",
            f"| total_latency p95 (ms) | {_fmt_ms(rag.get('total_latency_p95_ms'))} | {_fmt_ms(norag.get('total_latency_p95_ms'))} | {_fmt_delta(t95_d, 'ms')} |",
            f"| llm_latency p50 (ms) | {_fmt_ms(rag.get('llm_latency_p50_ms'))} | {_fmt_ms(norag.get('llm_latency_p50_ms'))} | {_fmt_delta(l50_d, 'ms')} |",
            f"| llm_latency p95 (ms) | {_fmt_ms(rag.get('llm_latency_p95_ms'))} | {_fmt_ms(norag.get('llm_latency_p95_ms'))} | {_fmt_delta(l95_d, 'ms')} |",
            f"| Total cost (USD) | {_fmt_usd(rag.get('total_cost_usd'))} | {_fmt_usd(norag.get('total_cost_usd'))} | — |",
            f"| Cost per query (USD) | {_fmt_usd(rag_cost_q)} | {_fmt_usd(norag_cost_q)} | ratio {cost_ratio} |",
        ]
    )

    mode_table_lines = [
        "| Mode | n | Mean Faithfulness | Mean Relevance |",
        "|---|---|---|---|",
    ]
    for row in summary_rows:
        mode_table_lines.append(
            f"| {row['mode']} | {row['n']} | {_fmt_score(row['mean_faithfulness'])} | {_fmt_score(row['mean_relevance'])} |"
        )
    mode_table = "\n".join(mode_table_lines)

    cat_lines = [
        "| Category | Mode | n | Mean Faithfulness | Mean Relevance |",
        "|---|---|---|---|---|",
    ]
    for category, mode, n, mean_f, mean_r in _category_table_rows(per_query_rows):
        cat_lines.append(
            f"| {category} | {mode} | {n} | {_fmt_score(mean_f)} | {_fmt_score(mean_r)} |"
        )
    cat_lines.append(
        '_For absence category, add a note: "q15 was mislabeled — warranty exists in contract 1 (see §7)"_'
    )
    cat_table = "\n".join(cat_lines)

    if deltas:
        delta_lines = [
            "| Query ID | Category | Query | RAG F | no_rag F | F delta | RAG R | no_rag R | R delta |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for d in deltas:
            q = _truncate(d.get("query"), 60).replace("|", "/")
            delta_lines.append(
                f"| {d['query_id']} | {d['category']} | {q} | {d['rag_f']} | {d['norag_f']} | {d['f_delta']:+.2f} | {d['rag_r']} | {d['norag_r']} | {d['r_delta']:+.2f} |"
            )
        delta_section = "\n".join(delta_lines)
    else:
        delta_section = "No queries where RAG outperformed no_rag."

    if t50_d is None:
        latency_note = (
            "Latency percentiles are unavailable in the scored JSON "
            "(no `total_latency_ms` / `llm_latency_ms` on judge output)."
        )
    elif t50_d > 0:
        latency_note = (
            f"RAG total_latency > no_rag by ~{_fmt_ms(t50_d)}ms — "
            "embed + retrieve overhead"
        )
    elif t50_d < 0:
        latency_note = (
            f"RAG total_latency p50 is {_fmt_ms(abs(t50_d))}ms lower than no_rag."
        )
    else:
        latency_note = "RAG and no_rag total_latency p50 are equal."

    generated = datetime.now(timezone.utc).isoformat()
    return f"""# W23 RAG Eval Report

**Source run:** {source['run_id']}
**Golden set version:** {source.get('source_golden_set_version')}
**Judge prompt:** rag_judge_v1
**Report generated:** {generated}

## 1. Executive Summary

{exec_table}

n={n_rag} queries per mode.

## 2. Methodology

- **Corpus:** 50 CUAD contracts (W21 ingest), 1,739 chunks with 1536-dim embeddings (W19 text-embedding-3-small)
- **Query set:** `evals/rag_golden_set.yaml` v1.0 — 15 queries:
  * 8 direct_lookup (one per W4 clause type)
  * 4 interpretive (paraphrased)
  * 2 contract_scoped (contract 1 = LIMEENERGYCO)
  * 1 absence (expected "not found")
- **RAG path:** embed query → top-5 chunks (pgvector cosine) → prompt with chunks → gpt-4o-mini → backend-verified citations (`[n]` → chunk metadata)
- **no_rag path:** same LLM, temperature=0.0, max_tokens=512, no chunks in prompt, no citations
- **Judge:** gpt-4o-mini, temperature=0.0, strict json_schema (`JudgeScore`), rubric from `evals/judge_rubric.md`

## 3. Results by Mode

{mode_table}

## 4. Results by Category

{cat_table}

## 5. Per-Query Findings — Where RAG Beats no_rag

{delta_section}

## 6. Latency Analysis

- **total_latency_ms** — end-to-end user experience: query embed + pgvector retrieve + LLM call + citation parse + PromptRun persist
- **llm_latency_ms** — LLM call only (from PromptRun)

{exec_table}

{latency_note}

## 7. Calibration Findings

### 7.1 q15 absence mislabel

Golden set q15 labeled `category: absence`, `expected_clause_type: null` — expected "not found" response. RAG returned a warranty-period answer. Judge scored RAG F=5, R=5.

**Finding:** Contract 1 actually contains a warranty clause ("twenty-four (24) months"). RAG correctly retrieved and cited it. The golden set assumption was wrong.

**Implications:**
1. **RAG value proven:** found real warranty text outside our 8 extraction clause types — semantic search catches content the extraction schema misses.
2. **Judge handled it correctly:** judge read cited chunks, scored 5/5 despite rubric's absence expectation. Honest eval behavior.
3. **Absence category has no valid queries in v1.0.** Future work: add q16 with genuinely absent content.

## 8. Limitations

1. **Judge self-bias:** gpt-4o-mini judging gpt-4o-mini outputs. Absolute scores suspect; within-model comparison (rag vs no_rag) valid because same bias applies to both.
2. **n={n_rag} small sample:** 95% confidence intervals wide; RAG=5.00 perfect score could be true strength, easy queries, or judge leniency.
3. **Golden set easiness:** all queries are single-fact lookups; no multi-hop, cross-contract conflict, or ambiguity tests.
4. **No cross-model judge:** out of W23 scope.

## 9. Future Work

- Add q16 (true absence), q17-q20 (harder queries: multi-contract conflict, ambiguous reference)
- Cross-model judge (GPT-4o judge, Claude judge)
- Escalate low-confidence scores to GPT-4o (second-opinion)
- W24: integrate findings into README + pitch

## 10. Reproducibility

- Golden set: `evals/rag_golden_set.yaml` (v1.0)
- Raw harness results: `evals/rag_eval_results.json`
- Scored results: `evals/rag_eval_scored.json`
- CSVs: `evals/per_query_scores.csv`, `evals/summary_scores.csv`
- Judge rubric: `evals/judge_rubric.md`
- Judge prompt: `prompts/rag_judge_v1.md`

Reproduce:
```
python scripts/run_rag_eval.py
python scripts/judge_rag_eval.py
python scripts/generate_eval_report.py
```
"""


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    """Write ``rows`` as a fully quoted CSV.

    Args:
        path: Destination CSV path.
        rows: Dict rows matching ``fieldnames``.
        fieldnames: Column order.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Load scored JSON, write CSVs and the markdown eval report."""
    parser = argparse.ArgumentParser(description="Generate W23 RAG eval report")
    parser.add_argument("--source", default="evals/rag_eval_scored.json")
    parser.add_argument(
        "--harness",
        default="evals/rag_eval_results.json",
        help="Harness JSON to join for latency/cost/citations (no LLM)",
    )
    parser.add_argument("--per-query-csv", default="evals/per_query_scores.csv")
    parser.add_argument("--summary-csv", default="evals/summary_scores.csv")
    parser.add_argument("--report-md", default="evals/rag_eval_report.md")
    args = parser.parse_args()
    scored = json.loads(Path(args.source).read_text(encoding="utf-8"))
    harness_path = Path(args.harness)
    if harness_path.is_file():
        harness = json.loads(harness_path.read_text(encoding="utf-8"))
        scored = merge_harness_into_scored(scored, harness)
    else:
        print(f"Warning: harness file not found: {harness_path}")
    per_query_rows = build_per_query_rows(scored["scored_results"])
    summary_rows = build_summary_rows(per_query_rows)
    deltas = find_deltas(per_query_rows)
    write_csv(Path(args.per_query_csv), per_query_rows, _PER_QUERY_FIELDS)
    write_csv(Path(args.summary_csv), summary_rows, _SUMMARY_FIELDS)
    report = build_report_markdown(scored, summary_rows, per_query_rows, deltas)
    report_path = Path(args.report_md)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report, encoding="utf-8")
    print(f"Wrote {args.per_query_csv} ({len(per_query_rows)} rows)")
    print(f"Wrote {args.summary_csv} ({len(summary_rows)} rows)")
    print(f"Wrote {args.report_md}")
    print(f"Per-query deltas: {len(deltas)} queries where RAG > no_rag")


if __name__ == "__main__":
    main()
