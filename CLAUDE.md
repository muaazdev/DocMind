# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

DocMind is a production-grade, multi-tenant RAG (Retrieval-Augmented Generation) platform. Organizations upload documents (PDF, DOCX, TXT, CSV) and query them with AI, receiving streamed, cited answers backed by hybrid search and Cohere reranking. Built as a portfolio project demonstrating enterprise AI engineering.

## Spec-Driven Development

This project uses spec-driven development. **Before starting any task**:
1. Read `docmind-spec/constitution.md` — the governing document that overrides all other decisions
2. Read `docmind-spec/spec.md` and `docmind-spec/plan.md` for requirements and architecture
3. Read `docmind-spec/data-model.md` for the database schema
4. Read `docmind-spec/tasks.md` for the current task and its acceptance criteria
5. Implement exactly what the task specifies — no scope creep, no extra features

Tasks are in `docmind-spec/tasks.md`, organized into 5 phases (Foundation → RAG Core → Evaluation → Frontend → Polish). Implement in order. Mark `[x]` only when all acceptance criteria pass.

## Tech Stack

- **Backend**: Python 3.12, FastAPI (async), SQLAlchemy 2 (async), Alembic, Pydantic
- **Frontend**: Next.js 15 (App Router), TypeScript strict, shadcn/ui, prompt-kit, Recharts, Tailwind CSS
- **Storage**: PostgreSQL 17, Redis 7, ChromaDB (dev) / Pinecone (prod)
- **AI/ML**: OpenAI (GPT-5-mini + text-embedding-3-small), Cohere reranker, LangChain 1.x, RAGAS 0.4+, rank_bm25
- **Infra**: Docker Compose, GitHub Actions

## Commands

```bash
# Full stack
docker compose up                    # Start all services (backend, frontend, postgres, redis, chromadb)

# Backend
make dev                             # Run backend in dev mode
make test                            # Run all backend tests
make lint                            # Run black + ruff + mypy
make migrate                         # Run alembic upgrade head
pytest tests/unit/test_parsers.py    # Run a single test file
pytest tests/unit/ -k "test_chunker" # Run tests matching a pattern

# Frontend
cd frontend && npm run dev           # Dev server
cd frontend && npm run lint          # ESLint
cd frontend && npm run build         # Production build

# Migrations
alembic upgrade head                 # Apply all migrations
alembic downgrade -1                 # Rollback one migration
alembic revision --autogenerate -m "description"  # Create new migration
```

## Architecture

**Layered pattern**: API → Core → Adapters. No business logic in route handlers.

```
backend/
├── api/routes/          # Thin FastAPI routes (auth, documents, chat, eval, analytics)
├── core/
│   ├── rag/             # engine.py orchestrates: embed → [dense || BM25] → RRF → rerank → GPT-5-mini stream
│   ├── ingestion/       # pipeline.py: parse → chunk → embed → store (async, job status in Redis)
│   ├── vectorstore/     # VectorStoreInterface ABC — ChromaDB and Pinecone implementations
│   └── evaluation/      # RAGAS pipeline: synthetic Q&A → RAG → score
├── adapters/            # External service clients (OpenAI, Cohere, Redis)
├── models/              # SQLAlchemy ORM models
├── schemas/             # Pydantic request/response schemas
├── config.py            # Pydantic BaseSettings — all config from env
├── database.py          # Async engine + session factory
└── main.py              # App factory with lifespan

frontend/
├── app/                 # Next.js App Router: /login, /dashboard/{documents,chat,evaluation}
├── components/          # React components (chat with prompt-kit, documents, eval)
├── lib/                 # API client, SSE streaming helpers, auth context, hooks
└── types/               # Shared TypeScript types
```

## Key Patterns

- **Multi-tenancy**: Every DB row has `tenant_id`. ChromaDB collections namespaced as `{tenant_id}_{collection_name}`. Tenant isolation enforced at the adapter layer, never trusted from request body.
- **Auth**: API key (`X-API-Key` header), bcrypt-hashed in DB with `dm_live_` prefix for fast lookup. `get_current_tenant` FastAPI dependency on all protected routes.
- **Streaming**: Chat responses via SSE with event types: `token`, `citations`, `done`.
- **Async everywhere**: All I/O uses async/await. No sync DB calls in async FastAPI context.
- **Logging**: `structlog` at every service boundary. Never `print()`.
- **Config**: All values from env via Pydantic Settings in `config.py`. Never hardcoded.
- **Vector store swap**: `VECTOR_STORE=chroma` or `VECTOR_STORE=pinecone` env var toggles implementation.
- **Ingestion jobs**: Async via BackgroundTask, status tracked in Redis with stages: `queued → parsing → chunking → embedding → storing → ready`.

## Code Style

- **Backend**: `black` + `isort` formatting, `ruff` linting, `mypy --strict` type checking
- **Frontend**: `prettier` formatting, `eslint` linting, `tsc --strict`
- **Commits**: Conventional Commits (`feat:`, `fix:`, `chore:`, `test:`, `docs:`)
- **Branches**: `<task-id>-<slug>` (e.g., `003-hybrid-retriever`)

## API Design

All routes prefixed `/v1/`. Auth required on all endpoints except `/health` and `/ready`. Standard error format:
```json
{"error": {"code": "DOCUMENT_NOT_FOUND", "message": "...", "details": {}}}
```

## Testing

- Tests written alongside implementation, not after
- `pytest` + `pytest-asyncio` for backend, Playwright for E2E
- Use `pytest-mock` for external API calls (OpenAI, Cohere)
- Test fixtures in `tests/fixtures/`

## MCP Tools

- **Context7**: Always use Context7 MCP when needing library/API documentation, code generation, setup or configuration steps — do not wait to be asked. Use `resolve-library-id` then `query-docs` for any library used in this project.
