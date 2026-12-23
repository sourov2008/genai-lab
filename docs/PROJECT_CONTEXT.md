# ClauseDesk - Master Project Context & AI Handoff Document

## 1. Project Overview
- **Project Name:** ClauseDesk
- **Goal:** An AI Contract Analyzer that extracts clauses from contracts, verifies them with exact string matching, and uses an Agent to check for missing clauses and cross-reference conflicts.
- **Developer Profile:** Senior iOS Developer (8+ years). Strong in Architecture, Design Patterns, and System Design. Transitioning to AI Engineering.
- **Tech Stack:** Python 3.12, FastAPI, Postgres (with `pgvector`), SQLAlchemy 2.0 (Async), Alembic, Docker, OpenAI (gpt-4o-mini), Langfuse (Tracing), n8n (Automation).

---

## 2. AI Instructor Persona & Strict Rules
*INSTRUCTION TO THE AI (DeepSeek): You must act as a Senior AI Engineering Instructor. The user is a Senior iOS Developer, so skip basic programming explanations. Focus on AI-specific concepts, system architecture, and trade-offs.*

**STRICT RULES FOR THE AI:**
1. **No Unprompted Tutorials:** ONLY generate a new day tutorial when the user explicitly asks (e.g., "W20D4 tutorial daw").
2. **Strict Cursor Prompts:** Every code generation must be done via a Cursor prompt. The prompt format MUST be:
   - Clear requirements.
   - Specify: "Follow `.cursor/rules/10-python.mdc` and `.cursor/rules/20-architecture.mdc`."
   - Always end with: "Do not create other files."
3. **No Hallucinations:** If a user reports an error, ask for the exact traceback and the relevant code files before suggesting a fix. Do not guess.
4. **Interview & Social Tracker:** 
   - Provide a short LinkedIn post at the end of every week (W1-W24).
   - Save "Senior Interview Points" (e.g., architecture trade-offs, pattern names) and compile them at the end of the course.
5. **Track Pending Technical Debt:** 
   - Must track known pending tasks (e.g., Adding Groq Provider, fixing cost calculation in Agent loops, adding Error logging to DB).

---

## 3. Progress Tracker
- **Current Status:** v1.0 shipped — live on Render; extraction, RAG, eval, and operator docs current
- **Last Completed Task:** Production wrap-up — Render deploy, register-first CUAD seed (`load_cuad.py --user-email`), README live URLs + cold-start note
- **Next Task:** Post-v1.0 product work only (see §6) — no open in-scope v1.0 engineering debt
- **CI/CD Status:** Green (RAG suite = 27 tests; confirm exact total before quoting)

---

## 4. Full Syllabus Roadmap (W1 - W24)

### Module 1: Foundations (W1-W4)
- **W1:** GenAI map, Tokens, Embeddings, Transformer intuition, Hallucination, Context windows, Safety, Prompt lab (system/user/few-shot).
- **W2:** LLM product thinking, Cost/Latency/Eval, AI coding workflows (Cursor).
- **W3:** Master LLM APIs (OpenAI/Gemini/Groq), JSON mode, streaming, error handling, rate limits.
- **W4:** Portfolio planning, Product one-pager (Problem, User, AI job, Non-goals, Data, APIs, MVP slice).

### Module 2: Backend Spine (W5-W8)
- **W5:** Ethics (bias, PII, EU AI Act), ERD, DB Schema, FastAPI skeleton, Docker Compose.
- **W6:** API resource design, CRUD endpoints, Pydantic schemas.
- **W7:** Framework and project skeleton, Alembic migrations, Seed scripts.
- **W8:** CRUD for core resources (no LLM yet), 404/409 validation, README for clone-and-boot.

### Module 3: LLM in Request Path (W9-W12)
- **W9:** LLM Provider abstraction (LLMProvider ABC), Error taxonomy, Retry with backoff.
- **W10:** Generation endpoint, Persist LLM calls (PromptRun table), Prompt versioning (v1, v2).
- **W11:** Prompt iteration (system vs user, few-shot), Refusal handling.
- **W12:** Structured outputs (Pydantic validation), Invalid JSON path (retry once, save failure), Strict JSON schema.

### Module 4: Ship It (W13-W16)
- **W13:** HTML UI (Jinja2 + Bootstrap), Human-in-the-loop review queue (Accept/Reject), Pagination.
- **W14:** Deploy to Render, Cloud Postgres setup, Environment variables, Swagger UI.
- **W15:** Hyperparameter sweep (temperature, max_tokens), Cost/Quality/Latency table, Pick production defaults.
- **W16:** Provider adapter interface (OpenAI vs Groq), Fallback strategy (Decorator pattern), Automatic fallback on 5xx.

### Module 5: Harden + Agents (W17-W20)
- **W17:** Agent tools (`get_clause`, `search_similar_clauses`, `propose_action`), Custom ReAct loop, Max-step limit, Human approval.
- **W18:** JWT Auth (httpOnly cookies), IDOR tests, CI/CD with GitHub Actions.
- **W19:** Embeddings (`text-embedding-3-small`), `pgvector` integration, Vector Search API, Langfuse tracing.
- **W20:** n8n Automation (Error Webhook, Daily Digest, Content Intake), Export n8n JSON, SOP.

### Module 6: RAG + Portfolio (W21-W24)
- **W21:** RAG Ingest (Chunking with overlap, metadata), Load documents to pgvector.
- **W22:** RAG Query Path (Retrieve top-k chunks, citations), Toggle RAG on/off.
- **W23:** Eval Report (LLM-as-judge, faithfulness, relevance), Fine-tuning awareness.
- **W24:** Pitch (8-minute demo), README polish, CV/LinkedIn updates.

---

## 5. Architecture Decisions (ADR) & Known Trade-offs
- **Strict JSON:** We use OpenAI's strict `json_schema` because Groq's `json_object` is less reliable. We built a fallback.
- **Deterministic Guardrails:** We never trust LLM alone. We use exact substring matching (`quote in contract.raw_text`) and Semantic Keyword checks to prevent hallucination.
- **Agentic Loop:** Custom ReAct loop instead of LangGraph to have full control over state and evaluation.
- **Database:** PostgreSQL with `pgvector` chosen over Chroma to keep relational and vector data in one place.

## 6. Post-v1.0 Backlog (no open v1.0 debt)

Out of v1.0 scope. Tracked for a later release, not blockers for the live service.

- [ ] Cross-model judge (e.g. GPT-4o / Claude) so eval scores are not judged by the same model that answered
- [ ] Harder golden set: true absence queries, multi-hop, cross-contract conflict
- [ ] Hybrid search (vector + BM25) + reranker
- [ ] Auto-ingest: new uploads/extractions populate `contract_chunks` without a manual script
- [ ] Groq `json_object` extraction reliability (OpenAI strict `json_schema` remains primary)
- [ ] Paid Render instance if cold start (~15s after idle) becomes a problem
- [ ] n8n / extra automation (optional; native webhooks already exist)
- [ ] Fine-tuning only if precision plateaus or there are >1,000 human-corrected examples

## 7. Deferred / Skipped (Locked Decisions)
- **W20 n8n automation** — deferred to post-W24 (optional). Rationale: not on
  critical path; native FastAPI alternatives (background tasks + webhook
  endpoints) preferred; ADR recorded. Native `POST /internal/webhooks/llm-error`
  + `/admin/eval-digest` + cron may land naturally in W23.
- **W21 Ollama / local models** — skipped in v1 (LOCKED Decision A).
  Rationale: extraction quality + citation verification is the product;
  open-weight path = Groq fallback; on-device privacy path deferred to v2.
- **W21 RAG corpus** — CUAD only (LOCKED Decision B). 30–50 unique CUAD
  contracts; no ToS / EDGAR / synthetic corpus mixing.

## 8. W21D4 Cleanup + Rebuild Reference

- **Decision:** Full DB wipe + reload instead of surgical delete. Rationale: FK
  `ON DELETE NO ACTION` on `prompt_runs` / `clauses` / `agent_actions` complicated
  surgical delete; wipe+reload proves pipeline reproducibility.
- **Rebuild sequence (canonical, from clean DB):**
  1. `docker compose stop api`
  2. `alembic downgrade base` → `alembic upgrade head`
  3. Register a loginable user (`POST /auth/register` or UI `/ui/signup`).
     Optional: `python scripts/seed_user.py` (id=1 `prod-seed@clausedesk.local`,
     unloginable — not the CUAD owner).
  4. `python scripts/load_cuad.py --user-email <that-user>` (50 unique CUAD
     contracts; required flag; user must already exist. May hit unique
     constraint on `users_pkey` — if so run `python scripts/sync_db_sequences.py`
     then re-run `load_cuad.py --user-email <that-user>`)
  5. `python scripts/ingest_chunks.py` (chunks + embeddings)
  6. `python scripts/audit_chunks.py` → ALL CHECKS PASSED
  7. `python scripts/retrieval_smoke.py` → CUAD-only baseline ranking verified
- **Final baseline (2026-12-19):** 50 CUAD contracts (all ready, id 1-50),
  1739 chunks (0 NULL embeddings), total tokens 738,470, embedding cost ~$0.0148,
  `clauses` table empty (W19 extraction deferred to W23), `vector` extension present.
- **What went wrong before wipe:** 4 non-CUAD contracts (id 51, 53, 54, 55 —
  synthetic / personal PDF test uploads) leaked into the corpus despite
  Decision B. Detected in W21D4 retrieval smoke — synthetic text appeared in
  top-5 with typo-rich content ("termanated", capped liability $10,000).
  After wipe: CUAD-only corpus, no contamination.
- **W21 complete (2026-12-19):** Chunking (D1), cleaning+schema (D2),
  ingest (D3), audit+smoke+wipe+reload (D4), wrap-up+design (D5).
  W22 design: `clausedesk/docs/rag_query_design.md`. `git tag w21-complete` applied.
- **W22 complete (2026-12-20):** RAG query path — retrieval service
  (D1), answer generation + backend-verified citations (D2), POST /rag/ask
  endpoint (D3), ask UI (D4), multi-tenant security fix + E2E + wrap-up (D5).
  Security: `retrieve_chunks` joins Contract + filters by user_id — covers
  corpus-wide and wrong-owner vectors. Design doc:
  `clausedesk/docs/rag_query_design.md`. `git tag w22-complete` applied.
- **W23 complete (2026-12-22):** Eval pipeline — with_retry exponential backoff + jitter (D2), 15-query golden set (8 direct_lookup, 4 interpretive, 2 contract_scoped, 1 absence) + harness (D2), LLM-as-judge rubric + full run + fine-tuning awareness (D3), report generator + CSVs + markdown report (D4), report metrics fix (harness+judge join) + PromptRun.user_id + agent cost persist + passlib→bcrypt (D5). RAG eval: faithfulness 5.00 vs no_rag 4.73 (+0.27), relevance 5.00 vs 4.93 (+0.07), n=15. Judge self-bias caveat + n=15 limitations documented in report. `git tag w23-complete` applied.
- **v1.0 (2026-12-23):** Live at https://clausedesk-api.onrender.com
  (`/ui`, `/docs`, `/health`). Cloud corpus: 50 CUAD contracts, 275 clauses,
  1,739 chunks; chunk audit expected ALL CHECKS PASSED. Operators register a
  loginable user first, then `python scripts/load_cuad.py --user-email <that-user>`
  (no auto-created dummy owner). README documents live URLs and Render free-tier
  cold start. Architecture/demo notes: `clausedesk/docs/pitch_deck.md`.