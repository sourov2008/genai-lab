# ClauseDesk — 8-Minute Pitch Deck

**Format:** 6 main slides + 1 links slide · **Total time:** 8:00  
**Repo:** https://github.com/sourov2008/genai-lab  
**Live:** https://clausedesk-api.onrender.com · **UI:** /ui · **Swagger:** /docs

---

## Slide 1 — Problem, User & Why an LLM (90 seconds)

**Problem:** German-based freelance software developers receive English US/UK commercial contracts (NDAs, MSAs, license agreements) and need to spot 8 critical clause types fast — without paying legal fees for a first pass.

**User:** German-based freelance developers reviewing English commercial contracts.

**AI job:** Extract 8 clause types as structured JSON — `termination`, `liability_cap`, `governing_law`, `payment_terms`, `confidentiality`, `ip_ownership`, `renewal`, `non_compete`.

**Why an LLM (and what it is NOT):**
- LLMs are good at reading unstructured legal prose and locating clauses.
- **Not a chatbot. Not legal advice. Not a drafter.**
- **Core principle:** *LLM reads. Code verifies. Human decides.*
  - OpenAI strict JSON schema → deterministic quote check (`quote in contract.raw_text`) + keyword guardrails → human review queue.
  - Never auto-approve on model confidence alone.

---

## Slide 2 — Live Demo (3 minutes)

**Demo path (auth-protected):**
1. **Login** — JWT httpOnly cookie at `/ui` (use the loginable account that owns the CUAD seed; `load_cuad.py --user-email`). Multi-tenant isolation: users only see their own contracts.
2. **Corpus** — 50 CUAD contracts pre-seeded (CC BY 4.0, US commercial law), 275 extracted clauses, 1,739 chunks.
3. **Extraction & review** — 8 clause types with verified source quotes; human review queue.
4. **RAG query** — `POST /rag/ask` (or Ask UI): *"What is the governing law?"* → answer cites `[4]` → backend-verified span: chunk 32, `char_start=37240`, `char_end=39031`, similarity `0.287` → exact quote in contract 1 (*Laws of the State of Illinois*).
5. **RAG toggle** — same query with `rag=false` → general knowledge answer, `citations: []`, `rag_enabled: false`.
6. **Swagger** — `/docs` shows `POST /rag/ask` contract + auth (HTTPBearer).

**Fallback:** if live Render is cold (15s free-tier spin-down), show recorded 3-min demo video (`docs/demo_script.md`). Warm-up `/health` 2 minutes before demo.

---

## Slide 3 — Architecture (90 seconds)

**Request path:** Client → FastAPI router → service layer → LLM (`gpt-4o-mini` primary, Groq fallback on 5xx/429/timeout) → Postgres 16 + `pgvector`.

**Two isolated vector indexes (never mixed):**
- `clauses.embedding` (W19) — extracted clause quotes → `GET /contracts/search?q=` + agent tool `search_similar_clauses`
- `contract_chunks.embedding` (W21) — chunked full contract text (512-token chunks, 64 overlap, exact `char_start:char_end`) → W22 RAG retrieve + cite

**Key components:**
- **Deterministic verification:** `quote in contract.raw_text` + keyword guardrails; review queue.
- **Custom ReAct agent** (not LangGraph): 3 tools, max 5 steps, human approval for irreversible actions.
- **Backend-verified citations:** LLM cites `[n]` only (closed set); backend maps `[n]` → chunk metadata from DB. Out-of-range dropped + logged. Hallucination-proof by construction.
- **Layers (one-way):** `routers → services → models / db / llm / rag → core`.

---

## Slide 4 — Numbers & Eval (90 seconds)

**W23 RAG eval — 15 golden queries × 2 modes (LLM-as-judge, gpt-4o-mini, 0–5):**

| Metric | RAG | no_rag | Delta |
|---|---:|---:|---:|
| Faithfulness | **5.00** | 4.73 | +0.27 |
| Relevance | **5.00** | 4.93 | +0.07 |
| total_latency p50 (ms) | 3,785 | 2,236 | — |
| total_cost (USD / query) | $0.00626 | $0.0013 | — |

- **Where RAG won:** confidentiality (F 3→5), liability (F 3→5), contract-scoped termination (R 4→5).
- **W15 hyperparameter defaults:** `temperature=0.0`, `max_tokens=1024` (JSON validity 90%→100% for ~$0.007 / 1k requests).
- **One-time cloud corpus seed:** ~$0.07 (50 contracts extraction + 1,739 chunk embeddings); 84 tests pass in CI.

**Honest limitations (documented):**
- Judge self-bias (same model); n=15 small; golden set single-fact lookups; q15 absence mislabel (found real 24-month warranty outside 8 extraction types); Groq `json_object` less reliable than OpenAI strict schema; no fine-tuning in v1.

---

## Slide 5 — Ethics, Limits & 90-Day Roadmap (60 seconds)

**Ethics & safety:**
- Corpus: CUAD (CC BY 4.0, public, no PII).
- Human-in-the-loop review queue; never auto-approve; not legal advice disclaimer.
- EU AI Act awareness; multi-tenant `user_id` isolation on retrieval.

**Limits:** cross-model judge not yet wired; harder multi-hop/conflict queries missing; Groq json_object extraction gap; auto-ingest hook manual; n8n deferred.

**Next 90 days:**
1. Cross-model judge (GPT-4o/Claude) + harder golden set (q16 true absence, multi-contract conflict).
2. Hybrid search (vector + BM25) + reranker; auto-ingest background job.
3. Production hardening: Render Starter (no cold start), Langfuse keys, cost/user analytics (`PromptRun.user_id` already in DB).

---

## Slide 6 — Links (30 seconds)

- **Repo:** https://github.com/sourov2008/genai-lab
- **Live API:** https://clausedesk-api.onrender.com
- **UI:** https://clausedesk-api.onrender.com/ui
- **Swagger:** https://clausedesk-api.onrender.com/docs
- **Eval report:** `evals/rag_eval_report.md`
- **Design docs:** `docs/PROJECT_CONTEXT.md`, `docs/rag_query_design.md`, `docs/fine_tuning_awareness.md`
