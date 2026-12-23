# ClauseDesk — 8-Minute Pitch & 3-Minute Demo Script

## Pre-demo checklist (T-5 minutes)

1. **Warm up Render (free tier cold start ~15s):**
   ```bash
   curl -s https://clausedesk-api.onrender.com/health
   # expect {"status":"ok","db":"ok"} — retry if first call cold
   ```
2. **Warm up LLM + DB path (optional 1 RAG call):**
   ```bash
   # login via Swagger or curl to get Bearer token, then:
   # POST /rag/ask {"query":"What is the governing law?","contract_id":1,"k":5,"rag":true}
   ```
3. Verify login works at https://clausedesk-api.onrender.com/ui with the loginable account that owns the CUAD seed (`load_cuad.py --user-email`).
4. Open tabs in order:
   - Tab 1: `/ui` dashboard (50 contracts)
   - Tab 2: `/ui/contracts/1/ask` (Ask page)
   - Tab 3: `/docs` Swagger
   - Tab 4: `evals/rag_eval_report.md` (numbers backup)
   - Tab 5 (fallback): recorded demo video file
5. Close/silence notifications; **never show `.env` or API keys**.
6. Ensure OpenAI API key balance > $0.10 (one live query ~$0.0003).

## 8-minute timing table

| Time | Segment | What to show / say |
|---|---|---|
| 0:00–1:30 | Problem, user, why LLM | Slide 1; principle: LLM reads, code verifies, human decides |
| 1:30–4:30 | Live demo | Login → 50 contracts → contract 1 Ask → RAG answer + citation span → rag=false toggle → `/docs` |
| 4:30–6:00 | Architecture | Slide 3; two vector indexes; backend-verified `[n]` lookup; ReAct agent; layer flow |
| 6:00–7:30 | Numbers & eval | Slide 4; W23 table; honest limitations; cost profile |
| 7:30–8:00 | Ethics + 90-day + links | Slide 5–6; CUAD license, HITL, roadmap, repo/live URLs |

## Live demo click-path (3 minutes)

1. **Dashboard** (`/ui`): logged in as the CUAD seed owner; 50 CUAD contracts visible; upload form visible (user journey: register → upload → extract).
2. **Contract 1 detail**: show status ready, extracted clauses (8 types), **Ask a question** button.
3. **Ask page**:
   - Query: `What is the governing law?`
   - k: `5`, RAG checked → **Ask**
   - Point at answer (`...State of Illinois [4]...`) and citations table: `source=LIMEENERGYCO... (#1)`, `chunk=32`, `chars=37240–39031`, `sim=0.287`.
   - Say: "The LLM only emitted `[4]`; backend resolved the exact span from `contract_chunks`."
4. **Toggle RAG off**: uncheck RAG → Ask → general answer, `No-RAG mode` badge, no citations.
5. **Swagger** (`/docs`): show `POST /rag/ask` auth (HTTPBearer) and response schema (`answer`, `citations`, `rag_enabled`, `prompt_run_id`).
6. **Optional:** open analytics / PromptRun note — every call logs provider, model, tokens, cost, latency.

## Cold-start mitigation & fallback

- **15s Render free tier spin-down:** warm up `/health` at T-5 min and T-1 min.
- **If UI/API stalls during demo:** switch to Tab 5 recorded 3-min demo video; keep talking through architecture.
- **If OpenAI 401/expired:** show recorded video; mention key rotation policy (`README` → How to Rotate API Keys).
- **If RAG returns empty:** show `evals/rag_eval_scored.json` + `rag_eval_report.md` backup evidence.

## 3-minute recorded demo script (for backup + submission)

**Recording setup:** 1080p, browser zoom 110–125%, clean profile, no keys, no notifications. Record via QuickTime or OBS.

| Time | Screen | Narration cue |
|---|---|---|
| 0:00–0:20 | `/ui` dashboard | "ClauseDesk — authenticated dashboard, 50 CUAD contracts seeded, user isolation." |
| 0:20–0:50 | Upload form + contract detail | "User uploads PDF/TXT; extraction produces 8 clause types with verified quotes and review queue." |
| 0:50–1:40 | Ask page RAG query | "Ask governing law; top-5 chunks retrieved; answer cites [4]; backend maps to char span 37240–39031." |
| 1:40–2:10 | RAG off toggle | "Same model, same temperature 0.0; no chunks → general answer, zero citations." |
| 2:10–2:35 | Swagger `/docs` | "Auth-protected `POST /rag/ask`, HTTPBearer, strict schema." |
| 2:35–3:00 | Eval report tab | "W23 eval: RAG faithfulness 5.00 vs 4.73; limitations documented; repo + live URL." |

**After recording:** save as `docs/media/demo_3min.mp4` (or keep external link in README/D3 notes — do not commit large binary if >50MB).
