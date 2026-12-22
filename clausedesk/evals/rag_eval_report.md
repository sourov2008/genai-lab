# W23 RAG Eval Report

**Source run:** 2026-12-21T23:35:42.820429+00:00
**Golden set version:** 1.0
**Judge prompt:** rag_judge_v1
**Report generated:** 2026-12-22T11:28:24.875044+00:00

## 1. Executive Summary

| Metric | RAG | no_rag | Delta (RAG − no_rag) |
|---|---|---|---|
| Faithfulness (0-5) | 5.00 | 4.73 | +0.27 |
| Relevance (0-5) | 5.00 | 4.93 | +0.07 |
| total_latency p50 (ms) | 3785 | 2236 | +1549 |
| total_latency p95 (ms) | 5346 | 4843 | +503 |
| llm_latency p50 (ms) | 3270 | 2207 | +1063 |
| llm_latency p95 (ms) | 4838 | 4794 | +44 |
| Total cost (USD) | 0.006260 | 0.001318 | — |
| Cost per query (USD) | 0.000417 | 0.000088 | ratio 4.7x |

n=15 queries per mode.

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

| Mode | n | Mean Faithfulness | Mean Relevance |
|---|---|---|---|
| rag | 15 | 5.00 | 5.00 |
| no_rag | 15 | 4.73 | 4.93 |

## 4. Results by Category

| Category | Mode | n | Mean Faithfulness | Mean Relevance |
|---|---|---|---|---|
| direct_lookup | rag | 8 | 5.00 | 5.00 |
| direct_lookup | no_rag | 8 | 4.75 | 5.00 |
| interpretive | rag | 4 | 5.00 | 5.00 |
| interpretive | no_rag | 4 | 4.50 | 5.00 |
| contract_scoped | rag | 2 | 5.00 | 5.00 |
| contract_scoped | no_rag | 2 | 5.00 | 4.50 |
| absence | rag | 1 | 5.00 | 5.00 |
| absence | no_rag | 1 | 5.00 | 5.00 |
_For absence category, add a note: "q15 was mislabeled — warranty exists in contract 1 (see §7)"_

## 5. Per-Query Findings — Where RAG Beats no_rag

| Query ID | Category | Query | RAG F | no_rag F | F delta | RAG R | no_rag R | R delta |
|---|---|---|---|---|---|---|---|---|
| q05 | direct_lookup | What confidentiality obligations are specified? | 5 | 3 | +2.00 | 5 | 5 | +0.00 |
| q11 | interpretive | What kind of liability protections exist? | 5 | 3 | +2.00 | 5 | 5 | +0.00 |
| q14 | contract_scoped | What is the termination provision of this contract? | 5 | 5 | +0.00 | 5 | 4 | +1.00 |

## 6. Latency Analysis

- **total_latency_ms** — end-to-end user experience: query embed + pgvector retrieve + LLM call + citation parse + PromptRun persist
- **llm_latency_ms** — LLM call only (from PromptRun)

| Metric | RAG | no_rag | Delta (RAG − no_rag) |
|---|---|---|---|
| Faithfulness (0-5) | 5.00 | 4.73 | +0.27 |
| Relevance (0-5) | 5.00 | 4.93 | +0.07 |
| total_latency p50 (ms) | 3785 | 2236 | +1549 |
| total_latency p95 (ms) | 5346 | 4843 | +503 |
| llm_latency p50 (ms) | 3270 | 2207 | +1063 |
| llm_latency p95 (ms) | 4838 | 4794 | +44 |
| Total cost (USD) | 0.006260 | 0.001318 | — |
| Cost per query (USD) | 0.000417 | 0.000088 | ratio 4.7x |

RAG total_latency > no_rag by ~1549ms — embed + retrieve overhead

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
2. **n=15 small sample:** 95% confidence intervals wide; RAG=5.00 perfect score could be true strength, easy queries, or judge leniency.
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
