# Demo Recording Checklist (3-minute video)

## Before recording
- [ ] `curl -s https://clausedesk-api.onrender.com/health` → `{"status":"ok","db":"ok"}` (warm-up)
- [ ] Login works in `/ui` with the loginable account that owns the CUAD seed (`load_cuad.py --user-email`); 50 contracts visible
- [ ] One test RAG query succeeded (Illinois citation `[4]`, chunk 32, chars 37240–39031)
- [ ] Browser zoom 110–125%; bookmarks bar/history clean; notifications off
- [ ] No `.env`, no API keys, no terminal tokens on screen
- [ ] Resolution 1080p; mic checked; cursor highlight optional

## Recording order (max 3:00)
1. 0:00–0:20 Dashboard `/ui` — 50 CUAD contracts, auth state as the CUAD seed owner
2. 0:20–0:50 Upload form / contract detail — extraction + review queue framing
3. 0:50–1:40 Ask page — RAG query + citation span + similarity
4. 1:40–2:10 RAG unchecked — no citations, `No-RAG mode`
5. 2:10–2:35 Swagger `/docs` — `POST /rag/ask` + HTTPBearer
6. 2:35–3:00 Eval report — RAG 5.00 vs no_rag 4.73 + limitations + live URL

## After recording
- [ ] Trim dead air / cold-start wait
- [ ] Export 1080p MP4 (<50MB for repo; else upload link)
- [ ] Store at `docs/media/demo_3min.mp4` or link in `docs/demo_script.md`
- [ ] Verify audio clear, no secrets visible in any frame
