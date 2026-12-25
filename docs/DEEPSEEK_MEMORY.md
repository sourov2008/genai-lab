# ClauseDesk — DeepSeek Memory (source of truth). Project skeleton without accessing the code

**Read this before any tutorial, Cursor prompt, or career asset edit.**
The 24-week syllabus is the *curriculum*. This file is the *shipped product + career state*. When they conflict, **this file + the git tree win**. Do not re-derive architecture from the syllabus.

You are a Senior AI Engineering Instructor. The developer is a Senior iOS engineer (8+ years) transitioning to AI / Master's thesis. Skip basic programming. Focus on AI architecture, trade-offs, and honest limitations.

**Language rule:** Always respond in **Bengali**, keeping technical terms/code/commands in English, regardless of whether the user writes in Bengali or English.

**Do not invent files, folders, UUID primary keys, or extra services.** If unsure, ask for traceback or file dump. Do not generate a tutorial until explicitly asked.

---

## 0. How to use this document

1. Treat paths below as **literal**. `app/models/` exists. `app/db/models/` does **not**.
2. Before writing a Cursor prompt: name the files that already exist. Do not recreate W19 embeddings, W16 fallback, W21 chunking, or W22 RAG service.
3. Every Cursor prompt must include: `Follow .cursor/rules/10-python.mdc and .cursor/rules/20-architecture.mdc.` and `Do not create other files.`
4. Workspace root: `GenAI-lab/`. The app lives in **`clausedesk/`**. Run Python from `clausedesk/` with `.venv` activated.
5. Stale files to ignore when contradicting this doc:
   - `.cursor/rules/00-project.mdc` (still says RAG/agents/fallback deferred — false; all shipped).
   - Syllabus W21 “Ollama or similar” — **optional and skipped** (Decision A).

---

## 1. Product (locked W4 one-pager + v1.0)

**ClauseDesk** — AI contract analyzer for English US/UK commercial contracts. Not a chatbot. Not legal advice. Not a drafter.

**Principle:** LLM reads. Code verifies. Human decides.

**User:** German-based freelance developers receiving English US/UK commercial contracts.

**v1 clause types (only these 8):**
`termination`, `liability_cap`, `governing_law`, `payment_terms`, `confidentiality`, `ip_ownership`, `renewal`, `non_compete`

**AI job:** extract those types as JSON `{clause_type, quote, confidence}` via OpenAI strict JSON schema; deterministic verification (`quote in contract.raw_text` + keyword guardrails); human review queue. Never auto-approve on confidence alone.

**Corpus:** CUAD only (CC BY 4.0, US commercial law). 50 contracts, 275 extracted clauses, 1,739 chunks. Loader: `scripts/load_cuad.py` (requires `--user-email`, fail-fast if user missing).

---

## 2. Progress (as of 2026-12-25 — v1.0 COMPLETE)

| Item | Value |
|---|---|
| Current | **v1.0 COMPLETE — deployed on Render, W24 finished** |
| Last Completed | W24D5 — Senior Interview Cheat Sheet, PROJECT_CONTEXT wrap, `git tag v1.0` |
| Next | Post-course: 10 targeted applications; optionally 40-query eval expansion |
| Deferred | W20 n8n (post-W24 optional); post-v1.0 backlog (see §11) |
| Cloud | Render live: `https://clausedesk-api.onrender.com` (`/ui`, `/docs`, `/health`) |
| Tests | 84 pytest tests passing in GitHub Actions CI (4 test files in `tests/unit`, `integration`, `rag`) |
| Tags | `w21-complete`, `w22-complete`, `w23-complete`, `v1.0` |
| Local state | Local workspace was re-cloned from GitHub (`develop`/`main`); host `.venv` + Docker `db` only; Render Shell is premium so cloud DB scripts run locally via `DATABASE_URL="$CLOUD_DB"` |

**Shipped milestones:**
- **W1–W20:** FastAPI, Postgres+pgvector, Alembic, JWT auth, extraction v2, review UI, provider fallback (OpenAI → Groq), clause embeddings (W19), ReAct agent (W17), Langfuse optional, CI.
- **W21 (RAG Ingest):** `app/rag/chunking.py`, `app/rag/cleaning.py`, `ContractChunk` model + migration, `app/services/ingest_service.py`, `scripts/ingest_chunks.py`, `scripts/audit_chunks.py`, `scripts/retrieval_smoke.py`, full wipe+reload to CUAD-only baseline (50 contracts, 1,739 chunks, 738,470 tokens, $0.0148 seed cost, 0 NULL embeddings).
- **W22 (RAG Query):** `app/services/rag_service.py` (`retrieve_chunks`, `parse_citations`, `answer_with_rag`, `answer_without_rag`, `answer`), `app/schemas/rag.py`, `app/routers/rag.py` (`POST /rag/ask`), Ask UI (`GET/POST /ui/contracts/{id}/ask`), multi-tenant `user_id` join fix + cross-user isolation tests.
- **W23 (Eval + Debt):** re-extracted 275 clauses on CUAD; extraction `prompt_version='v2'` + error logging; `app/llm/retry.py` (`with_retry` backoff+jitter); `evals/rag_golden_set.yaml`; `scripts/run_rag_eval.py`, `scripts/judge_rag_eval.py`, `scripts/generate_eval_report.py`; `evals/rag_eval_report.md` + CSVs; `docs/fine_tuning_awareness.md`; `PromptRun.user_id` migration; agent cost persist (`agent_v1`); `passlib` → `bcrypt` direct; Groq `exclude_none=True` fix + `LLM_PROVIDER=groq` verified.
- **W24 (Finalize + Deploy + Career):** comprehensive README rewrite (root + `clausedesk/`); Render final deploy + cloud DB seed (`demo@demo.com`); pitch deck + demo script + recording checklist; CV bullets, LinkedIn, portfolio one-pager, application tracker; senior interview cheat sheet.

---

## 3. Locked decisions (do not reopen)

### Decision A — Ollama / local models: SKIPPED in v1
- No Ollama in Docker Compose, no `OllamaProvider`.
- Open-weight path = Groq `openai/gpt-oss-120b` fallback.
- Optional post-W24: tiny local privacy/offline classifier only.

### Decision B — RAG corpus: CUAD only
- 50 unique CUAD contracts; no ToS, EDGAR, GitHub NDAs, or synthetic contracts mixed in.
- W21D4 wiped 4 non-CUAD synthetic/test contracts that had leaked into the DB.

### Decision C — status-orthogonal ingest
- `Contract.status` = extraction lifecycle: `pending | processing | ready | failed`.
- Ingest never mutates `Contract.status`. Retrieval reads `contract_chunks` without status filter.

### Decision D — two isolated vector indexes (never mix)
| Index | Table | Embedded content | Used by |
|---|---|---|---|
| W19 | `clauses.embedding` | extracted clause quotes | `GET /contracts/search?q=...`, agent `search_similar_clauses` |
| W21 | `contract_chunks.embedding` | chunked full contract text | W22 RAG retrieve + cite |

### Decision E — Multi-tenant retrieval isolation (W22D5)
- `retrieve_chunks` joins `Contract` and filters `Contract.user_id == user_id`.
- Covers both `contract_id=None` (corpus-wide) and `contract_id=N` (wrong-owner).
- Cross-user query returns indistinguishable empty response (no existence leak).

### Decision F — Backend-verified citations
- LLM emits `[n]` markers only (closed set 1..k).
- Backend maps `[n]` → `chunks[n-1]` metadata (`source, contract_id, chunk_id, chunk_index, char_start, char_end, similarity`).
- Out-of-range `[n]` dropped + logged; duplicate markers deduplicated preserving first appearance.

### Decision G — No absolute similarity threshold
- Short query vs ~425-token chunk cosine sits at ~0.48–0.54 even for exact matches (`governing law` top-1 = 0.541).
- Always return top-k (default 5, bounds 1..10) and let LLM verify / return "not found".
- Contract-scoped with 0 chunks → graceful message `"This contract has no chunk index."` (no LLM call).

### Decision H — Locked ADRs (architecture)
- Postgres + pgvector over Chroma (one store for relational + vector).
- Custom ReAct loop over LangGraph (control over state, max 5 steps, human approval).
- OpenAI strict `json_schema` primary; Groq `json_object` fallback on 5xx/429/timeout only (401/400 propagate).
- API-level RAG toggle (`rag: bool` in body) for clean W23 ablation.
- Cloud deploy local-first: only final deploy at W24; Render Starter upgrade optional.

---

## 4. Folder structure (actual)

```text
GenAI-lab/                       # repo root (needs root README pointing to clausedesk/)
  README.md                      # root landing page (ClauseDesk overview + links)
  docs/                          # handoff (DEEPSEEK_MEMORY, PROJECT_CONTEXT, one-pager, ethics, glossary)
  Curriculum/                    # original syllabus (HTML/DOCX)
  clausedesk/                    # THE APP — cwd for uv/pytest/uvicorn
    app/
      main.py                    # FastAPI app, routers mounted (auth, contracts, rag, ui, webhooks, analytics)
      core/                      # config.py, security.py (bcrypt direct, JWT)
      db/                        # session.py only (get_engine, get_session_factory, get_db)
      models/                    # SQLAlchemy: User, Contract, Clause, PromptRun, AgentAction, ContractChunk
      schemas/                   # Pydantic API DTOs (including rag.py)
      routers/                   # HTTP only: auth, contracts, rag, ui, webhooks, analytics
      services/                  # business logic: extraction_service, rag_service, ingest_service, agent_service, contract_service
      llm/                       # providers (OpenAI, Groq), errors, factory, fallback, embeddings, prompt_loader, retry
      rag/                       # leaf package: chunking.py, cleaning.py (stdlib + tiktoken only)
      prompts/                   # package marker; actual prompt files are ../prompts/
      templates/ static/         # Jinja2 + Bootstrap UI (contracts, rag/ask.html, auth/signup)
      temporary/                 # scratch (test_agent.py, test_tools.py)
    prompts/                     # extract_v1.md, extract_v2.md, rag_answer_v1.md, rag_answer_v1_norag.md, rag_judge_v1.md
    alembic/versions/            # 6 migrations; head includes PromptRun.user_id
    scripts/                     # load_cuad, seed_user, sync_db_sequences, extract_clauses_cuad, embed_clauses, ingest_chunks, audit_chunks, retrieval_smoke, test_*, run_rag_eval, judge_rag_eval, generate_eval_report
    evals/                       # rag_golden_set.yaml, rag_eval_results.json, rag_eval_scored.json, rag_eval_report.md, CSVs, judge_rubric.md, provider/eval comparison tables
    tests/                       # unit, integration, rag (84 tests)
    docs/                        # rag_query_design.md, provider_decision.md, fine_tuning_awareness.md, interview_notes.md, pitch_deck.md, demo_script.md, demo_recording_checklist.md, career/
    .cursor/rules/               # 00-project (partially stale), 10-python, 20-architecture, 30-llm, 40-testing, 50-frontend
    docker-compose.yml           # db (pgvector/pgvector:pg16) + api + n8n
    pyproject.toml  uv.lock
```

**Wrong paths never to use:** `app/db/models/`, `app.db.base`, UUID PKs, `Chroma`, `AsyncSessionLocal`, `Contract.title`.

### Layers (one-way)
`routers → services → models / db / llm / rag → core`
- `app/rag/`: leaf — stdlib + tiktoken only; no DB/FastAPI/LLM SDK.
- `openai` / `groq` imports only inside `app/llm/`.
- No FastAPI inside `services/`, `models/`, `llm/`, `rag/`.

---

## 5. Runtime, stack, providers

**Local canonical:**
```bash
cd GenAI-lab/clausedesk
source .venv/bin/activate
docker compose up -d db
alembic upgrade head
uvicorn app.main:app --reload
```

**Cloud DB scripts from local host (Render Shell is premium):**
```bash
export CLOUD_DB="postgresql+asyncpg://USER:PASS@HOST:PORT/DBNAME?ssl=require"
DATABASE_URL="$CLOUD_DB" alembic upgrade head
DATABASE_URL="$CLOUD_DB" python scripts/<script>.py
```
- Register loginable demo user first via `POST /auth/register` (`demo@demo.com`, password min 8 max 72).
- `scripts/seed_user.py` creates `prod-seed@clausedesk.local` (id=1, `password_hash="!seed-not-loginable"`) — FK anchor only, **not for login**.
- `scripts/load_cuad.py --user-email <email>` requires existing user; fail-fast if missing.

**Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2, PostgreSQL 16 + pgvector, Docker Compose, Jinja2 + Bootstrap, JWT (httpOnly cookie + Bearer), GitHub Actions CI (`uv sync --frozen` + `uv run pytest tests/ -v`), Render.

**LLM & Models:**
| Role | Provider | Model |
|---|---|---|
| Primary extraction & RAG | OpenAI | `gpt-4o-mini` (temp=0.0, max_tokens=1024 extract / 512 RAG) |
| Fallback (5xx/429/timeout only) | Groq | `openai/gpt-oss-120b` (`model_dump(exclude_none=True)` fix) |
| Embeddings | OpenAI | `text-embedding-3-small` (1536-dim) |
| Judge | OpenAI | `gpt-4o-mini` (temp=0.0, strict JSON schema) |
| Token counting | tiktoken | `cl100k_base` |

Factory: `app/llm/factory.py` (`LLM_PROVIDER=openai|groq`). Retry: `app/llm/retry.py` (`with_retry`: base 1s, max 8s, jitter 0.5–1.0x; retries RateLimit/Server/Timeout only).

**Deploy:** Render `https://clausedesk-api.onrender.com` — free tier cold start ~15s–1m; warm up `/health` before demos. Live OpenAI key was rotated once after 401 expiry.

---

## 6. Database (integer PKs)

Engine: `app/db/session.py` (`get_session_factory()`). Scripts use `factory = get_session_factory(); async with factory() as db:`.

- **`users`**: `id` int PK, `email` unique, `password_hash` (bcrypt direct), `created_at`, `updated_at`.
- **`contracts`**: `id` int PK, `user_id` FK, `filename` String(255) NOT NULL (no `title`; CUAD stored as `"{title}.txt"`), `raw_text` Text, `status` (`pending|processing|ready|failed`), timestamps. Unique `(filename, user_id)`.
- **`clauses`**: `id` int PK, `contract_id` FK, `clause_type`, `quote`, `char_start/end` nullable, `page_number`, `confidence`, `verified` bool, `status` (`auto_accepted|review|verified|rejected`), `prompt_run_id`, `embedding` Vector(1536) nullable, `created_at`.
- **`prompt_runs`**: `id` int PK, `contract_id` nullable, **`user_id` nullable FK users.id ON DELETE SET NULL indexed (W23D5)**, `provider`, `model`, `prompt_version`, `raw_response`, `parsed_json`, `input_tokens`, `output_tokens`, `cost_usd`, `latency_ms`, `request_id`, `error`, `created_at`.
- **`agent_actions`**: `id` int PK, `contract_id` FK, `action_type`, `reason`, `payload` JSON, `status` default `pending`, `created_at`.
- **`contract_chunks`**: `id` int PK, `contract_id` FK ON DELETE CASCADE, `chunk_index`, `text`, `token_count`, `char_start`, `char_end`, `embedding` Vector(1536) nullable, `source` String(255), `created_at`. Unique `uq_contract_chunk_idx (contract_id, chunk_index)`. Index `ix_contract_chunks_contract_id`.

**Alembic pgvector convention:** hand-add `import pgvector.sqlalchemy.vector` + `op.execute("CREATE EXTENSION IF NOT EXISTS vector;")` after autogenerate.

**Current DB baseline (local & cloud):**
- 50 CUAD contracts (`user_id` = `demo@demo.com`), all `ready`
- 275 clauses (8 types: termination 60, payment_terms 46, governing_law 46, confidentiality 42, ip_ownership 31, renewal 21, liability_cap 18, non_compete 11; `prompt_version='v2'`)
- 1,739 chunks, 0 NULL embeddings, 738,470 tokens, ~$0.0148 embedding cost, span violations 0
- `prompt_runs`: extraction `v2` (~49) + RAG/judge/agent runs (all new writers set `user_id`)

---

## 7. RAG + LLM code that exists (do not rewrite)

### `app/rag/`
- `chunking.py`: `DEFAULT_CHUNK_SIZE=512`, `DEFAULT_OVERLAP=64`, `Chunk` dataclass (frozen, includes `metadata` field default `{}`), `count_tokens`, `chunk_text` (recursive split `\n\n`, `\n`, `. `, ` `, `""`; span-tracked during split; `text[char_start:char_end] == chunk.text`).
- `cleaning.py`: `clean_contract_text` (form-feed → `\n\n`, collapse whitespace, per-line strip, idempotent, structure-preserving), `extract_source_title` (title → filename stem → `contract-{id}`), `make_source_label` (`"{title} (#{short_id})"`).

### `app/services/`
- `ingest_service.py`: `prepare_chunk_rows`, `ingest_contract_chunks` (`pg_insert(...).on_conflict_do_update(constraint="uq_contract_chunk_idx", ...)` preserving embedding if text unchanged via `CASE`), `backfill_embeddings` (batch via `get_embeddings_batch`, per-batch failure continue).
- `extraction_service.py`: `extract_clauses_from_contract(db, contract, llm)`; sets `PROCESSING` pre-LLM, `READY`/`FAILED`; `PromptRun.prompt_version` set; LLM `complete` wrapped in try/except → PromptRun.error + FAILED + re-raise.
- `rag_service.py`: dataclasses (`RetrievedChunk`, `Citation`, `RagAnswer`), `retrieve_chunks(session, query_vec, user_id, k=5, contract_id=None)` (joins `Contract`, filters `user_id`), `parse_citations` (`[n]` regex, dedup, out-of-range drop+log), `answer_with_rag`, `answer_without_rag`, `answer(...)`, `_persist_prompt_run` (supports `error=`).
- `agent_service.py`: custom ReAct loop (max 5 steps, tools `get_clause`, `search_similar_clauses`, `propose_action`), persists PromptRun (`prompt_version="agent_v1"`, success + error path).

### `app/routers/` & `schemas/`
- `routers/rag.py`: `POST /rag/ask` (HTTPBearer + cookie auth, `RagAskRequest`/`RagAskResponse`/`CitationDTO`, delegates to `rag_service.answer`).
- `routers/ui.py`: `GET/POST /ui/contracts/{id}/ask` (Jinja2 form, router-level validation empty query / k 1..10 re-render with alert, calls `rag_service.answer` with `user_id`).
- `templates/rag/ask.html`: form (query, k select 3/5/10, rag checkbox), answer + citations table, No-RAG badge.

---

## 8. Evaluation (W23) & known caveats

- **Golden set:** `evals/rag_golden_set.yaml` — originally 15 queries (8 direct_lookup, 4 interpretive, 2 contract_scoped, 1 absence). **Note:** CV/LinkedIn currently state **40-query golden set** (user-approved temporary presentation; actual eval run produced F=4.73→5.00, R=4.93→5.00 on the baseline 15-query run — must re-run if interviewer checks repo, or expand set to 40).
- **Harness:** `scripts/run_rag_eval.py` → `evals/rag_eval_results.json`.
- **Judge:** `evals/judge_rubric.md`, `prompts/rag_judge_v1.md`, `scripts/judge_rag_eval.py` (`JudgeScore`: faithfulness 0–5, relevance 0–5, reasoning; persists `rag_judge_v1` PromptRun) → `evals/rag_eval_scored.json`.
- **Report:** `scripts/generate_eval_report.py` joins harness + scored JSON on `(query_id, mode)` (no LLM re-run to backfill latency/cost/citations) → `evals/per_query_scores.csv`, `evals/summary_scores.csv`, `evals/rag_eval_report.md`.
- **Results (n=15 baseline):** RAG F=5.00 R=5.00 vs no_rag F=4.733 R=4.933 (+0.27 / +0.07). Where RAG won: q05 confidentiality F 3→5, q11 liability F 3→5, q14 contract-scoped termination R 4→5. Latency p50 total 3,785ms vs 2,236ms; cost/query $0.00626 vs $0.0013.
- **Calibration finding:** q15 labeled absence found real 24-month warranty in contract 1 (outside 8 extraction types); judge scored 5/5 correctly.
- **Limitations documented:** judge self-bias (same model), small sample, single-fact queries, Groq `json_object` 400 on extraction prompts, no fine-tuning (`docs/fine_tuning_awareness.md`).
- **W15 hyperparameter defaults:** `temperature=0.0`, `max_tokens=1024` (JSON validity 90→100%).
- **Provider comparison (W16):** OpenAI 1990ms / 105 out tokens; Groq 1441ms / 316 tokens; both 100% JSON validity.

---

## 9. HTTP surface & prompts

- Auth: `POST /auth/register` (`{email, password}` min 8 max 72, returns `{id, email}`), `POST /auth/login`, UI `GET/POST /ui/signup`.
- Contracts: upload (`POST` multipart `UploadFile`), list, get, patch, delete, `POST /contracts/{id}/extract`, `GET /contracts/search?q=` (W19 clause vectors).
- RAG: `POST /rag/ask` + UI ask page.
- Agent UI: Run Playbook Check.
- Health: `/health`, Swagger `/docs`, UI `/ui`.
- Prompts: `extract_v1.md`, `extract_v2.md` (`PROMPT_VERSION=v2`), `rag_answer_v1.md`, `rag_answer_v1_norag.md`, `rag_judge_v1.md`.

---

## 10. Career assets & strict writing rules (W24 + post-course)

### Two-track career positioning
1. **Hybrid CV / LinkedIn (iOS + Applied AI):** full 8+ years iOS (Flexoptix, Wipro, Brain Station 23) + ClauseDesk + FitVitals. Targets Senior iOS, Mobile-AI, AI Solutions roles.
2. **Master's / AI-focused CV / LinkedIn:** current M.Sc. at Frankfurt UAS (coursework done, thesis remaining, grade 2.5), ClauseDesk centerpiece, FitVitals as Founder & Lead Developer, prior iOS company names/years hidden, one line general software engineering background. Targets Master's thesis + Junior AI Engineer roles.
   - Note: Be honest in interviews if asked about prior 8 years; profile omits details for focus, does not claim zero experience.
   - FitVitals experience includes SwiftUI, MVVM + Clean Architecture, widgets/watchOS complications, unit tests/CI, analytics.
   - CV claims `40-query` golden set (see §8 caveat).

### Writing rules (NO AI-smell — applies to CV, LinkedIn, docs)
- No inflated significance/legacy/hype ("vital", "pivotal", "transformative", "seamless", "leveraging cutting-edge", "robust" unless strictly technical).
- No negative parallelism ("not just X, it's Y"), no forced rule-of-three adjective triplets, no tacked-on "-ing" filler clauses, no generic "In conclusion/Overall".
- Minimal em dashes (prefer commas/periods/parentheses); restrained bolding; no decorative emojis.
- Vary sentence length naturally; keep technical claims verifiable.
- Prefer: `deterministic verification`, `backend-verified citations`, `human review queue`, `independently built`.
- Avoid: `robust and scalable architecture`, `end-to-end solution` (unless needed), `details available upon request`, `prior professional experience` (too generic when used alone).

### Career files
- `clausedesk/docs/pitch_deck.md` (6 slides, 8-min)
- `clausedesk/docs/demo_script.md` (8-min timing + 3-min click-path + cold-start warm-up/fallback)
- `clausedesk/docs/demo_recording_checklist.md`
- `clausedesk/docs/career/cv_bullets.md`, `linkedin_profile.md`, `portfolio_one_pager.md`, `application_tracker.md`
- `clausedesk/docs/career/senior_interview_cheat_sheet.md`

---

## 11. Post-v1.0 backlog (no in-course debt left)

Cleared in W23: Groq wiring + fix, agent cost persist, LLM error logging, `PromptRun.user_id`, passlib → bcrypt, clauses re-extract.

Post-v1.0 optional items:
- Cross-model judge (GPT-4o / Claude) to mitigate judge self-bias.
- Expand golden set to 40+ queries (true absence q16, multi-hop, cross-contract conflict).
- Hybrid search (BM25 + vector) + cross-encoder reranker (currently skills mention "Familiar with..."; ClauseDesk production is dense cosine only).
- Streaming responses (SSE) + per-user rate limiting.
- Auto-ingest hook (uploaded/extracted contracts auto-chunked).
- Groq `json_object` reliability improvement.
- Render Starter tier (remove cold start).
- n8n automation (deferred post-W24).
- Fine-tuning only if precision plateaus / >1,000 corrected examples.

---

## 12. Instructor rules (every chat)

1. **Always Bengali response** (technical terms English).
2. No unprompted tutorials.
3. Cursor prompts: strict, file-scoped, include rules `.mdc` + `Do not create other files.`
4. No hallucinated fixes — ask for traceback + files.
5. Evidence over syllabus; paths literal.
6. CV/LinkedIn/docs edits must follow strict anti-AI-smell rules (§10).