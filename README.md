# ClauseDesk: Applied AI Contract Analyzer

This repository contains ClauseDesk, a backend service and interface for analyzing English commercial contracts. The main application lives in `clausedesk/`.

- Application code and setup: [clausedesk/README.md](clausedesk/README.md)
- Live API (Swagger): https://clausedesk-api.onrender.com/docs
- Web UI: https://clausedesk-api.onrender.com/ui
- Project context and design notes: [docs/PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md)

Note: the live service runs on a free tier and may take up to a minute to wake up after inactivity.

## What it does

ClauseDesk extracts eight clause types from contracts as structured JSON, verifies each returned quote against the original contract text, and routes uncertain results to a human review queue. It also answers questions about contracts using retrieval-augmented generation (RAG) over stored chunks, with citations resolved by the backend from database metadata.

- **Extraction and verification:** OpenAI strict JSON schema across eight clause types, followed by substring matching against `contract.raw_text` and type-specific keyword rules.
- **RAG query path:** 50 CUAD contracts chunked into 1,739 pieces (512 tokens with 64-token overlap) and indexed in Postgres with pgvector. The LLM emits citation markers only; the backend maps markers to stored spans.
- **Compliance agent:** custom ReAct loop with three tools, a five-step limit, and human approval for irreversible actions.
- **Provider fallback:** OpenAI (`gpt-4o-mini`) as primary with Groq (`openai/gpt-oss-120b`) fallback on 5xx, 429, or timeout.
- **Evaluation:** golden-set comparison between RAG and no-RAG modes using an LLM-as-judge rubric, tracking faithfulness, relevance, latency, and cost.

## Repository layout

```text
.
├── clausedesk/     # FastAPI application, database migrations, scripts, tests, and eval reports
├── docs/           # Project context, architecture decisions, and notes
└── README.md       # Repository overview
```

## Tech stack

Python 3.12, FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2, PostgreSQL 16, pgvector, Docker Compose, OpenAI API, Groq API, GitHub Actions, Render.

## Running locally

```bash
cd clausedesk
```

Follow the setup, seeding, and test instructions in [clausedesk/README.md](clausedesk/README.md).