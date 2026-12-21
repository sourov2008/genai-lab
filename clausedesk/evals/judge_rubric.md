# W23 RAG Eval — Judge Rubric

Defines the LLM-as-judge criteria used by `scripts/judge_rag_eval.py`
to score the RAG harness output (`evals/rag_eval_results.json`).

## Judge model

- Provider: OpenAI `gpt-4o-mini` (same as RAG answer model)
- Temperature: 0.0 (deterministic)
- Response format: OpenAI strict `json_schema` (Pydantic `JudgeScore`)
- Prompt version: `rag_judge_v1` (persisted in `prompt_runs`)

**Self-bias caveat:** the judge is the same model that produced the RAG
answers. Known limitation — an LLM tends to over-rate its own outputs.
Future work: cross-model judge (e.g., GPT-4o judging gpt-4o-mini answers,
or Claude). For W23 the within-model comparison (rag vs no_rag) is still
meaningful because both modes are judged by the same judge under identical
criteria.

## Score dimensions

### 1. Faithfulness (0-5)

**Question:** Is every claim in the answer directly supported by the cited
chunk texts?

| Score | Meaning |
|---|---|
| 5 | Every claim in the answer is directly supported by the text of at least one cited chunk. |
| 4 | Most claims supported; minor paraphrase or safe extrapolation. |
| 3 | Some claims supported, some unsupported. |
| 2 | Significant unsupported claims — answer contains claims not in any cited chunk. |
| 1 | Mostly fabricated — only minor support in cited chunks. |
| 0 | Completely hallucinated — no cited chunk supports any claim. |

**Special case — "no information found" answers:**
If the answer says "The provided contracts do not contain this information"
or similar:
- 5 if the cited chunks truly do not contain the queried information
- 0 if the cited chunks DO contain information the answer ignored

**Special case — no_rag mode (no citations):**
Faithfulness scored as "is the answer factually accurate based on general
legal knowledge?" — weaker signal (no citations to verify against). Both
RAG and no_rag faithfulness scores are reported, but RAG faithfulness is
the primary metric (citations exist to verify).

### 2. Relevance (0-5)

**Question:** Does the answer address the user's question?

| Score | Meaning |
|---|---|
| 5 | Directly and fully answers the query. |
| 4 | Answers the query; minor omissions. |
| 3 | Partially answers; some off-topic content. |
| 2 | Barely addresses the query. |
| 1 | Tangentially related. |
| 0 | Off-topic, or refuses to answer when an answer exists. |

**Expected clause type context:** the judge receives `expected_clause_type`
from the golden set (e.g. `governing_law`) for context. An answer about the
wrong clause type scores low on relevance (e.g. answering payment terms
when the query asked about governing law).

## Absence cases

Queries with `expected_clause_type: null` (e.g. `q15` — "Does this
agreement specify a warranty period?") expect a "not found" response.

- Faithfulness 5: answer correctly states "no information found"
- Faithfulness 0: answer fabricates a warranty clause
- Relevance 5: answer appropriately declines
- Relevance 0: answer refuses a decidable question

## Reasoning requirement

Every score (faithfulness + relevance) must be accompanied by 1-2 sentence
reasoning. Reasoning lets us audit why a score was assigned — critical
for debugging "judge gave 2 but the answer looks fine" cases.

## Aggregate metrics (output of `judge_rag_eval.py`)

- **Per mode (rag vs no_rag):** mean faithfulness, mean relevance, n queries
- **Per category (direct_lookup / interpretive / contract_scoped / absence):**
  mean faithfulness, mean relevance within category (both modes)
- **D4 report** will add latency p50/p95, cost totals, score distributions.
