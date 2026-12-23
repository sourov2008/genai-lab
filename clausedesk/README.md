![CI](https://github.com/sourov2008/genai-lab/actions/workflows/ci.yml/badge.svg)

# ClauseDesk — AI Contract Analyzer

**LLM reads. Code verifies. Human decides.**

ClauseDesk reads English commercial contracts, extracts a fixed set of clause types, verifies every quote deterministically, runs a custom ReAct compliance agent, and answers contract questions with **backend-verified RAG citations**. Code verifies citations; a human reviews what counts.

**Not a chatbot. Not legal advice. Not a drafter.**

**Current status (v1.0):** FastAPI + Postgres + pgvector, clause extraction with strict JSON schema, deterministic quote verification, review queue, custom ReAct compliance agent, clause embeddings (W19), RAG ingest pipeline (W21), RAG query path with backend-verified citations (W22), LLM-as-judge evaluation (W23), JWT auth, GitHub Actions CI (84 tests), Render deploy.

## Live Deployment

- **API:** [https://clausedesk-api.onrender.com](https://clausedesk-api.onrender.com)
- **UI:** [https://clausedesk-api.onrender.com/ui](https://clausedesk-api.onrender.com/ui)
- **Swagger:** [https://clausedesk-api.onrender.com/docs](https://clausedesk-api.onrender.com/docs)
- **Health:** [https://clausedesk-api.onrender.com/health](https://clausedesk-api.onrender.com/health)
- **Cold start:** Render free tier spins down after 15 min idle; first request takes ~15s. Warm up with `/health` before a demo.

## What it does

- **Clause extraction (W9-W12):** 8 clause types — `termination`, `liability_cap`, `governing_law`, `payment_terms`, `confidentiality`, `ip_ownership`, `renewal`, `non_compete` → JSON `{clause_type, quote, confidence}`. OpenAI strict `json_schema`; deterministic verification `quote in contract.raw_text` + keyword guardrails; review queue for low-confidence / failed verification.
- **Compliance agent (W17):** custom ReAct loop (not LangGraph), 3 tools (`get_clause`, `search_similar_clauses`, `propose_action`), max 5 steps, human approval for irreversible actions.
- **Semantic search (W19):** pgvector cosine on `clauses.embedding` (extracted clause quotes) — `GET /contracts/search?q=...`.
- **RAG query path (W22):** embed query → pgvector cosine top-k on `contract_chunks.embedding` (1,739 chunks) → prompt grounded on chunks → LLM answer + **backend-verified citations** (`[n]` → `{source, chunk_index, char_start, char_end, similarity}` via DB lookup; out-of-range `[n]` dropped + logged).
- **RAG on/off toggle:** API-level `rag: bool` in request body. Same LLM, temperature=0.0, max_tokens=512. Clean ablation.
- **Eval pipeline (W23):** 15-query golden set × 2 modes (rag vs no_rag), LLM-as-judge rubric (faithfulness + relevance 0-5 with reasoning), report with latency p50/p95 + cost breakdown + per-query deltas.

## Architecture

```mermaid
flowchart TB
    U[User<br/>browser / API client] -->|HTTP + JWT| R[FastAPI routers]
    R --> S[Services layer]
    S --> LLM[app/llm<br/>OpenAI primary<br/>Groq fallback]
    S --> DB[(Postgres 16<br/>+ pgvector)]
    S --> RAG[app/rag<br/>chunking + cleaning]

    LLM -->|text-embedding-3-small| DB
    LLM -->|gpt-4o-mini| DB
    RAG -->|chunks| DB

    S -->|PromptRun<br/>persist| DB

    subgraph DB_VIS[Two isolated vector indexes]
        V1["clauses.embedding<br/>(W19) — extracted clause quotes"]
        V2["contract_chunks.embedding<br/>(W21) — chunked full contract text"]
    end
    DB -.-> V1
    DB -.-> V2
```

**Request flow:** Client → FastAPI router → service layer → LLM (OpenAI primary, Groq fallback) → Postgres + pgvector. Routers parse HTTP and return DTOs. Services own extraction, verification, RAG retrieval, agent loop, and persistence. The LLM adapter is behind `LLMProvider`; quotes are checked in code before anything is auto-accepted. Postgres stores contracts, clauses, contract_chunks, prompt-run telemetry, agent actions.

**Two isolated vector indexes** — never mixed:
- `clauses.embedding` (W19) — extracted clause quotes → `GET /contracts/search?q=`, agent tool `search_similar_clauses`
- `contract_chunks.embedding` (W21) — chunked full contract text → RAG retrieve + cite

**Layers (one-way):** `routers → services → models / db / llm / rag → core`

## Tech stack

- **API:** Python 3.12, FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2
- **DB:** Postgres 16 + `pgvector` (relational + vector in one store)
- **LLM:** OpenAI `gpt-4o-mini` (primary), Groq `openai/gpt-oss-120b` (fallback on 5xx/429/timeout only)
- **Embeddings:** OpenAI `text-embedding-3-small` (1536-dim)
- **Token counting:** tiktoken `cl100k_base`
- **Observability:** Langfuse (optional; graceful no-op if keys absent)
- **UI:** Jinja2 + Bootstrap (no SPA, no JS framework)
- **Auth:** JWT (httpOnly cookie + Bearer)
- **CI:** GitHub Actions (`uv run pytest tests/ -v`, 84 tests)
- **Deploy:** Render (`clausedesk/render.yaml`)

## Authentication & Security

The API authenticates with **JWT** (JSON Web Tokens). Register at `POST /auth/register` and exchange email and password for a token at `POST /auth/login`. Passwords are hashed with **bcrypt** directly before storage.

- **HTML UI:** the login form sets an **httpOnly** `access_token` cookie so JavaScript cannot read the JWT (XSS protection).
- **API clients:** send `Authorization: Bearer <token>` on protected routes.
- **Protected contract routes** resolve the current user from the bearer token or cookie. Missing or invalid credentials return 401; the UI redirects to `/ui/login`.
- **Multi-tenant isolation:** `retrieve_chunks` joins `Contract` and filters by `Contract.user_id == current_user.id`. Cross-user contract queries return empty (no leak).

## Agentic Playbook Checker (W17)

An autonomous ReAct-loop agent (not LangGraph — full control over state and eval) that checks a contract against playbook rules. Tools: `get_clause` (DB lookup), `search_similar_clauses` (semantic search over clause embeddings), `propose_action` (flag for human review). Used to find missing clause types and cross-reference conflicts (e.g. a low liability cap vs unlimited indemnification).

- Loop bounded to **5 steps**.
- Irreversible actions go through `propose_action` and stay `pending` until a human approves.
- On the contract detail page, **Run Playbook Check** starts the agent and lists proposed actions.

## Semantic Search & Embeddings (W19)

`pgvector` + OpenAI embeddings (`text-embedding-3-small`, 1536-dim). **Clause quotes** are embedded into `clauses.embedding`; `GET /contracts/search?q=...` ranks by cosine distance. Ask in natural language (e.g. "What is the liability limit?") instead of matching exact keywords.

## RAG Query Path (W22)

Full flow: `POST /rag/ask` → validate → embed query → retrieve top-k chunks (cosine on `contract_chunks.embedding`, optional `contract_id` filter, `k` 1..10) → prompt grounded on chunks → LLM (temp=0.0, max_tokens=512) → parse answer → resolve citations via DB lookup → persist PromptRun → return `{answer, citations, rag_enabled, prompt_run_id}`.

- **Backend-verified citations:** LLM cites by `[n]` marker only (closed set — k possible choices). Backend maps `[n]` → `chunks[n-1].{source, contract_id, chunk_id, chunk_index, char_start, char_end, similarity}` — hallucination-proof by construction. Out-of-range `[n]` dropped + logged.
- **RAG on/off toggle:** `rag: bool` in request body (default true). `rag=false` returns answer from general knowledge, no citations, `rag_enabled: false`.
- **Empty retrieval:** contract-scoped query with 0 chunks → graceful `"This contract has no chunk index."` (no LLM call). Corpus-wide with no relevant chunks → LLM says `"The provided contracts do not contain this information."`
- **UI:** `GET/POST /ui/contracts/{id}/ask` — query textarea, k select (3/5/10), rag toggle, answer + citations table.
- **Design doc:** [`docs/rag_query_design.md`](docs/rag_query_design.md).

## Observability (Tracing)

**Langfuse** traces LLM generations and the agent's ReAct loop. Each LLM call records prompt, token counts, estimated cost — inspectable in the Langfuse dashboard. Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` (see `.env.example`). Graceful no-op if keys absent.

## Provider Switching

OpenAI and Groq both implement `LLMProvider`. Extraction, verification, RAG, and retries talk only to that interface; switching backends requires no service/router changes.

- Set `LLM_PROVIDER=openai` or `LLM_PROVIDER=groq` in `.env` (or Render Environment Variables). Restart / redeploy so the process picks up the new value.
- **Automatic fallback:** `FallbackProvider` decorator switches to secondary on 5xx / 429 / timeout only — auth (401) and bad-request (400) errors propagate without fallback.
- **Groq specific:** uses `json_object` mode (less reliable than OpenAI strict `json_schema`). Known limitation documented — see Limitations section.

## Provider Comparison (W15/W16)

Both providers achieve **100% JSON validity** on the golden set for extraction.

| Provider | Avg Latency (ms) | Avg Out Tokens | JSON Validity |
| :--- | ---: | ---: | ---: |
| Groq | 1441 | 316.5 | 100% |
| OpenAI | 1990 | 105.4 | 100% |

OpenAI is chosen as primary due to concise token generation (lower cost). Groq is used as a fallback for ultra-low latency during outages.

[Architecture Decision Record](docs/provider_decision.md) · [View Provider Comparison](evals/provider_comparison_table.md)

## Hyperparameter Evaluation (W15)

Hyperparameter sweep over the golden set (temperature × `max_tokens`) measured latency, JSON validity, token use, and estimated cost.

**Production defaults:** `temperature=0.0`, `max_tokens=1024`.

- Latency tracks output length, not temperature; `0.0` keeps extraction deterministic.
- 1024 tokens prevents JSON truncation (improving JSON validity from 90% to 100%) at a negligible cost increase of ~$0.007 per 1,000 requests.

[View the Hyperparameter Comparison Table](evals/evaluation_comparison_table.md)

## RAG Evaluation (W23)

**15 queries × 2 modes (rag vs no_rag), LLM-as-judge scoring.**

| Metric | RAG | no_rag | Delta |
|---|---|---|---|
| Faithfulness (0-5) | **5.00** | 4.73 | +0.27 |
| Relevance (0-5) | **5.00** | 4.93 | +0.07 |
| total_latency p50 (ms) | 3,785 | 2,236 | — |
| total_cost (USD) | $0.00626 | $0.0013 | — |

**Where RAG won:** confidentiality (F 3→5), liability (F 3→5), contract-scoped termination (R 4→5).

**Reproduce:**
```bash
python scripts/run_rag_eval.py            # harness: golden set × 2 modes → results JSON
python scripts/judge_rag_eval.py          # judge: LLM-as-judge rubric → scored JSON
python scripts/generate_eval_report.py    # report: CSV + markdown
```

**Full report:** [`evals/rag_eval_report.md`](evals/rag_eval_report.md)

## Limitations (honest)

- **Judge self-bias:** `gpt-4o-mini` judging `gpt-4o-mini` outputs. Absolute scores suspect; within-model comparison (RAG vs no_rag) valid because bias is symmetric. Cross-model judge is future work.
- **n=15 small sample:** RAG 5.00/5.00 may reflect easiness, judge leniency, or true strength — cannot disambiguate.
- **Golden set easiness:** single-fact lookups only; no multi-hop, no cross-contract conflict, no ambiguity tests.
- **q15 absence mislabel (documented):** golden set assumed contract 1 had no warranty; RAG found a real "24-month warranty" clause (outside our 8 extraction types). Judge correctly scored 5/5. Absence category has 0 valid queries in v1.0.
- **Groq `json_object` "Failed to validate JSON" 400** on extraction prompts — per W16 ADR, less reliable than OpenAI strict `json_schema`. W23 eval uses OpenAI primary; Groq fallback best-effort.
- **No fine-tuning** in v1 — see [`docs/fine_tuning_awareness.md`](docs/fine_tuning_awareness.md).

## How to Rotate API Keys

API keys live in Render Environment Variables, not in the repo. `.env` is for local development only and is not deployed.

1. Open the [Render Dashboard](https://dashboard.render.com).
2. Select the `clausedesk-api` service.
3. Go to **Environment**.
4. Update `OPENAI_API_KEY` (and `GROQ_API_KEY` if you use Groq).
5. Save. Render redeploys the service with the new value.

## Prerequisites

- Docker Desktop
- Python 3.12+ and [uv](https://docs.astral.sh/uv/) (only for host-machine development)

## Quick Start (Docker)

1. Clone the repository and enter the project folder:

```bash
cd clausedesk
```

2. Create a local environment file:

```bash
cp .env.example .env
```

3. Build and start the stack:

```bash
docker compose up -d --build
```

This single command starts Postgres and the FastAPI app. The API container waits until the database is healthy, then runs Alembic migrations (`alembic upgrade head`) before serving the API.

## Quick Start (Local — recommended for development)

```bash
cd clausedesk
cp .env.example .env   # set OPENAI_API_KEY (+ GROQ_API_KEY, LANGFUSE_* optional)
uv venv && source .venv/bin/activate
uv sync
docker compose up -d db
alembic upgrade head
# Register a real loginable user first (UI /ui/signup or POST /auth/register).
# Then load CUAD onto that account — --user-email is required; the script
# does not create users.
python scripts/load_cuad.py --user-email you@example.com
uvicorn app.main:app --reload
```

API: `http://localhost:8000` — Swagger at `/docs`, UI at `/ui`.

## Seeding Data

Corpus is **CUAD only** (Contract Understanding Atticus Dataset, CC BY 4.0, US commercial law). 50 unique contracts, 275 extracted clauses, 1,739 chunks.

```bash
# Initial setup — register first (UI or POST /auth/register), then:
python scripts/load_cuad.py --user-email you@example.com
# Optional: python scripts/seed_user.py  # id=1 prod-seed@clausedesk.local (unloginable)
# If unique constraint hits on users_pkey after manual ids:
python scripts/sync_db_sequences.py
python scripts/load_cuad.py --user-email you@example.com

# Extraction (W10-W12) — 8 clause types
python scripts/extract_clauses_cuad.py    # ~$0.05, ~5-10 min
python scripts/embed_clauses.py           # clause embeddings for W19 search

# RAG ingest (W21) — chunks + embeddings
python scripts/ingest_chunks.py           # ~$0.015, ~1-2 min
python scripts/audit_chunks.py            # verify (expected: ALL CHECKS PASSED)
```

Full rebuild sequence from clean DB: see [`docs/PROJECT_CONTEXT.md`](docs/PROJECT_CONTEXT.md) §8.

## Verify

- Health: [http://localhost:8000/health](http://localhost:8000/health) — expect `{"status": "ok", "db": "ok"}`
- Interactive docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- UI: [http://localhost:8000/ui](http://localhost:8000/ui)

## API Endpoints

- `POST /contracts/{contract_id}/extract` — LLM extraction (8 clause types). Requires `LLM_PROVIDER=openai|groq` + valid API key.
- `GET /contracts/search?q=...` — semantic search over clause embeddings (W19).
- `POST /rag/ask` — RAG query with backend-verified citations. Body: `{query, contract_id?, k?, rag?}`. Response: `{answer, citations[], rag_enabled, prompt_run_id}`.
- `POST /auth/register` / `POST /auth/login` — JWT auth (httpOnly cookie + Bearer).
- `POST /contracts/{id}/agent` — run ReAct compliance agent (UI button: **Run Playbook Check**).
- Full OpenAPI: `http://localhost:8000/docs`.

## Prompt Versioning & A/B Testing

Extraction prompts live in versioned files under `prompts/`:

- `prompts/extract_v1.md`
- `prompts/extract_v2.md`
- `prompts/rag_answer_v1.md`
- `prompts/rag_answer_v1_norag.md`
- `prompts/rag_judge_v1.md`

Switch the active extraction version with `PROMPT_VERSION` in `.env` (`v1` or `v2`). Loader reads `prompts/extract_{version}.md`. Restart the API after changing the variable.

## Running Tests

```bash
cd clausedesk
source .venv/bin/activate
pytest tests/ -v        # 84 tests
```

Tests use an in-memory SQLite database and run independently of Docker.

## Continuous Integration (CI)

GitHub Actions runs `pytest` on every push and pull request to `main` (see `.github/workflows/ci.yml`). Pipeline: `uv sync --frozen` → `uv run pytest tests/ -v`. Broken tests, regressions, auth/ownership checks fail the build before merge.

## Project structure

```text
clausedesk/
  app/
    core/        settings and shared config
    db/          async SQLAlchemy engine and sessions
    models/      persistence (User, Contract, Clause, PromptRun, AgentAction, ContractChunk)
    schemas/     Pydantic request/response DTOs
    routers/     HTTP endpoints only (auth, contracts, rag, ui, webhooks, analytics)
    services/    business logic (extraction, rag, agent, ingest, contract)
    llm/         provider adapters (OpenAI, Groq, FallbackProvider, factory, embeddings, prompt_loader, retry, errors)
    rag/         chunking + cleaning (pure utils — tiktoken only)
    prompts/     prompt loader package
    templates/   Jinja2 + Bootstrap templates
  prompts/       versioned prompts (extract_v1, extract_v2, rag_answer_v1, rag_answer_v1_norag, rag_judge_v1)
  alembic/       async migrations (head includes PromptRun.user_id)
  scripts/       seed, CUAD loader, extract_clauses_cuad, embed_clauses, ingest_chunks, audit_chunks, retrieval_smoke, test_*, run_rag_eval, judge_rag_eval, generate_eval_report, etc.
  evals/         rag_golden_set.yaml, rag_eval_results.json, rag_eval_scored.json, rag_eval_report.md, CSVs, judge_rubric.md, provider/eval comparison tables
  tests/         unit + integration + rag (84 tests)
  docs/          PROJECT_CONTEXT, rag_query_design, fine_tuning_awareness, provider_decision, interview_notes, one-pager, ethics, glossary
```

Dependency flow is one-way: `routers → services → models / db / llm / rag`. `core` is used by all layers. `app/rag/` is a leaf — tiktoken + stdlib only; no DB, no FastAPI, no LLM SDK.

## Docs

- [`docs/PROJECT_CONTEXT.md`](docs/PROJECT_CONTEXT.md) — shipped state, decisions, pending debt, rebuild sequence
- [`docs/rag_query_design.md`](docs/rag_query_design.md) — W22 committed design (API contract, citation format, acceptance criteria)
- [`docs/fine_tuning_awareness.md`](docs/fine_tuning_awareness.md) — when fine-tuning is / isn't worth it (W23 syllabus)
- [`docs/provider_decision.md`](docs/provider_decision.md) — OpenAI primary + Groq fallback ADR
- [`evals/rag_eval_report.md`](evals/rag_eval_report.md) — W23 eval report

## Disclaimer

Not legal advice. Extracted data requires human review.
