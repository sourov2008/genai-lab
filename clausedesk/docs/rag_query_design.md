# RAG Query Path Design

**Status:** Committed (W21D5). W22 implementation follows this.
**Owner:** ClauseDesk — AI Contract Analyzer.

## 1. Scope

**In scope (W22 must ship):**
- Retrieve k chunks for a user query.
- Ground the LLM prompt on retrieved chunks.
- Return answer + backend-verified citations.
- Handle empty retrieval gracefully.
- API-level RAG on/off toggle.
- UI: ask a question, show answer + sources.

**Non-goals (deferred):**
- Eval (LLM-as-judge, faithfulness, relevance) → W23
- Multi-turn chat, conversation history
- Reranking, hybrid search (vector + BM25) → post-W24 optional
- Re-extract clauses on CUAD → W23
- Any change to W19 `clauses.embedding` index (Decision D)

## 2. Request path (high level)

```
POST /rag/ask
  → validate body
  → embed query
  → retrieve top-k chunks (cosine distance on contract_chunks)
  → if k == 0 → empty retrieval path (§6)
  → build prompt from chunks
  → call LLMProvider (existing factory: OpenAI primary, Groq fallback)
  → parse response, resolve backend citations
  → persist PromptRun
  → return {answer, citations, rag_enabled, prompt_run_id}
```

## 3. API contract

**Endpoint:** `POST /rag/ask` — JWT auth (cookie + Bearer), same as other routes.

**Request body:**
```json
{
  "query": "What is the governing law?",
  "contract_id": 7,
  "k": 5,
  "rag": true
}
```

**Response:**
```json
{
  "answer": "The agreements specify...",
  "citations": [
    {
      "source": "LIMEENERGYCO_09_09_1999-EX-10-DISTRIBUTOR AGREEMENT (#1)",
      "contract_id": 1,
      "chunk_id": 42,
      "chunk_index": 3,
      "char_start": 1234,
      "char_end": 5678,
      "similarity": 0.541
    }
  ],
  "rag_enabled": true,
  "prompt_run_id": 987
}
```

When `rag=false`: `citations: []`, `rag_enabled: false`. Same LLM, same
temperature (0.0), same max_tokens (512), no context chunks.

## 4. Citation format — backend-verified

**Principle:** the LLM never fabricates offsets. It cites by index only.
Backend maps index → chunk metadata via DB lookup.

- Prompt gives chunks numbered `[1]`, `[2]`, ..., `[k]`.
- System prompt instructs: "Cite each chunk you use as `[n]`."
- LLM output cites `[1]`, `[2]`, ... — a closed set of choices.
- Backend parses the answer, finds `[n]` references, resolves each `n` to
  `chunks[n-1].{source, char_start, char_end, chunk_id}`.
- Frontend renders: `[1] LIMEENERGYCO... (#1) chars [1234:5678]`.

If the LLM references `[n]` out of range, that citation is dropped and
logged (never propagated).

Same principle as W9-W12 extraction verification: LLM proposes, code verifies.

## 5. RAG on/off toggle — API-level

- Body parameter `rag: bool` (default true).
- `rag=true`: system prompt grounds on retrieved chunks; citations attached.
- `rag=false`: system prompt instructs LLM to answer from training data
  only; no chunks fetched; `citations: []`; `rag_enabled: false`.
- Same LLM, temperature (0.0), max_tokens (512).
- Purpose: W23 eval compares faithfulness with vs without RAG. API-level
  (not UI-only) so eval harness can call programmatically.

## 6. Empty retrieval handling

**Decision:** no absolute similarity threshold. Always return top-k; let
the LLM verify.

**Why:** short query vs long chunk cosine similarity sits at ~0.48-0.54
even for perfect matches (W21D4 retrieval smoke: `governing law` top-1 =
0.541, a perfect CUAD match). No clean cutoff exists. Evidence-based, not
theoretical.

**Behavior:**
- Corpus-wide (`contract_id=None`): always return top-k. LLM instructed
  to say "The provided contracts do not contain this information." if
  chunks are irrelevant.
- Contract-scoped (`contract_id=N`): filter `contract_chunks WHERE
  contract_id = N`, then top-k. If 0 chunks → return
  `{answer: "This contract has no chunk index.", citations: [],
    rag_enabled: true, prompt_run_id: null}` — no LLM call.
- W23 tuning (if needed): relative threshold (top-1 vs top-2 gap) —
  evaluated against CUAD eval; not pre-committed.

## 7. UI (W22 scope)

- New route: `GET /contracts/{id}/ask` — Jinja2 + Bootstrap (same as W13).
- Form: query textarea, k selector (3/5/10), rag toggle checkbox.
- Result block: answer text + citations list (source, char span, similarity).
- `POST /contracts/{id}/ask` form handler → in-process `rag_service` call.
- Contract detail page → "Ask a question" button.
- No JS framework, no SPA.

## 8. Acceptance criteria (W22 exit gate)

- [ ] `POST /rag/ask` returns `answer` + non-empty `citations` when relevant chunks exist.
- [ ] `rag=false` returns `answer` without citations; `rag_enabled: false`.
- [ ] Corpus-wide irrelevant query → LLM "not found"; empty citations; no crash.
- [ ] Contract-scoped query (`contract_id=N`) filters chunks before top-k.
- [ ] Contract with 0 chunks → graceful response, no LLM call, no 5xx.
- [ ] Citation span verified: `raw_text[char_start:char_end] == chunk_text` (exact).
- [ ] `[n]` in LLM output resolves to real chunks; out-of-range `[n]` dropped + logged.
- [ ] `PromptRun` persisted (prompt_version, cost, latency).
- [ ] UI shows answer + sources; rag toggle works; empty retrieval message visible.
- [ ] W21D4 `retrieval_smoke.py` still passes — no chunk index regression.
- [ ] W19 `clauses.embedding` index and search endpoint untouched.
