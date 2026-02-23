# Constitution: DocMind
> The governing document for this project. All specs, plans, tasks, and implementations must conform to the rules defined here. This document overrides all other decisions.

---

## Project Vision

DocMind is a production-grade, multi-tenant RAG (Retrieval-Augmented Generation) platform that allows organizations to upload documents and query them with AI — getting accurate, cited answers backed by hybrid search and evaluation pipelines. It is built as a portfolio project by Muaaz (github.com/muaazdev) to demonstrate enterprise-level AI engineering capability to Upwork clients. Every architectural decision reflects how a senior engineer would build a real SaaS product, not a tutorial or prototype.

---

## Core Principles

- **Correctness over speed** — never ship broken code to meet a deadline
- **Explicit over implicit** — no magic, no hidden side effects, no framework monkey-patching
- **Spec is law** — implement exactly what's specified, nothing more, nothing less
- **Human in the loop** — stop and ask when requirements are ambiguous
- **Production patterns only** — streaming over blocking, async everywhere, config-driven over hardcoded
- **Typed everywhere** — Pydantic models at all I/O boundaries, TypeScript strict mode on frontend
- **Observability first** — structured logging (structlog) on every service boundary, not print()
- **One command startup** — `docker compose up` must bring the full stack up from cold start
- **No business logic in route handlers** — routes are thin; logic lives in core/
- **Secrets via env** — never hardcode keys, tokens, or credentials anywhere

---

## Technology Stack

| Layer            | Choice                          | Notes                                              |
|------------------|---------------------------------|----------------------------------------------------|
| Language         | Python 3.12 (backend)           | Async-first, fully typed                           |
| Language         | TypeScript (frontend)           | Strict mode, no `any`                              |
| Framework        | FastAPI                         | Async, Pydantic-native, OpenAPI auto-docs          |
| Frontend         | Next.js 15 (App Router)         | RSC + client components, shadcn/ui, prompt-kit     |
| Styling          | Tailwind CSS + shadcn/ui        | No custom CSS unless unavoidable                   |
| Chat UI          | prompt-kit (@prompt-kit/react)  | OpenAI-SDK-compatible chat primitives              |
| Charts           | Recharts                        | Eval dashboard visualizations                      |
| Database         | PostgreSQL 17                   | Tenants, documents, conversations, analytics       |
| ORM              | SQLAlchemy 2 (async)            | Alembic for migrations                             |
| Cache            | Redis 7                         | Session cache, rate limiting, job status           |
| Vector Store     | ChromaDB (local/dev)            | Abstracted behind VectorStoreInterface             |
| Vector Store     | Pinecone (prod toggle)          | Same interface, swap via config                    |
| Embeddings       | OpenAI text-embedding-3-small   | 1536-dim, cost-efficient                           |
| LLM              | OpenAI GPT-5-mini                   | Primary; model configurable per tenant             |
| Reranking        | Cohere cross-encoder            | Top-K reranking after hybrid retrieval             |
| Sparse Retrieval | rank_bm25                       | BM25 over stored chunk text                        |
| RAG Framework    | LangChain 1.x                   | Chains, memory, document loaders                   |
| Evaluation       | RAGAS 0.4+                      | Faithfulness, answer relevancy, context precision  |
| Infra            | Docker + Docker Compose         | All services containerized                         |
| CI/CD            | GitHub Actions                  | Lint + test on PR, build on merge to main          |
| Monitoring       | structlog + health endpoints    | `/health` and `/ready` on backend                  |

---

## Architecture Pattern

**Pattern**: Layered (API → Core → Adapters) with a clean separation between RAG pipeline components.

```
backend/
├── api/              # FastAPI routes — thin, no business logic
│   ├── routes/       # One file per domain: auth, documents, chat, eval, analytics
│   └── dependencies.py
├── core/             # All business logic — framework-agnostic
│   ├── rag/          # Retrieval, reranking, generation, memory
│   ├── ingestion/    # Parsing, chunking, embedding pipeline
│   ├── vectorstore/  # Abstract interface + ChromaDB/Pinecone impls
│   └── evaluation/   # RAGAS pipeline
├── adapters/         # External service clients (OpenAI, Cohere, Redis)
├── models/           # SQLAlchemy ORM models
├── schemas/          # Pydantic request/response schemas
├── config.py         # Pydantic Settings — all config from env
├── database.py       # Async engine + session factory
└── main.py           # FastAPI app factory

frontend/
├── app/              # Next.js App Router pages
├── components/       # React components (chat, documents, eval)
├── lib/              # API client, streaming helpers, hooks
└── types/            # Shared TypeScript types

infra/
├── docker-compose.yml
└── nginx/
```

---

## Development Standards

### Code Style
- Formatter: `black` + `isort` (backend), `prettier` (frontend)
- Linter: `ruff` (backend), `eslint` (frontend)
- Type checking: `mypy --strict` (backend), `tsc --strict` (frontend)
- Pre-commit hooks: yes — black, ruff, mypy must pass before commit

### Testing

| Level       | Tool              | Min Coverage | Notes                                 |
|-------------|-------------------|--------------|---------------------------------------|
| Unit        | pytest + pytest-asyncio | 70%   | Core RAG logic, chunking, parsers     |
| Integration | pytest            | 50%          | API routes with test DB               |
| E2E         | Playwright        | Key flows    | Upload → chat → citation flow         |

- Tests are written **as part of the task**, not after
- No task is marked `[x]` done without passing tests
- Use `pytest-mock` for external API calls (OpenAI, Cohere)

### Git Conventions
- Branch naming: `<task-id>-<slug>` (e.g., `003-hybrid-retriever`)
- Commit style: Conventional Commits (`feat:`, `fix:`, `chore:`, `test:`, `docs:`)
- PRs require: passing CI + spec acceptance checklist reviewed

### API Design
- Style: REST
- Versioning: `/v1/` prefix on all routes
- Auth: API Key (`X-API-Key` header), tenant-scoped
- Streaming: Server-Sent Events (SSE) for chat responses
- Error format:
```json
{
  "error": {
    "code": "DOCUMENT_NOT_FOUND",
    "message": "Document with id 'abc' does not exist",
    "details": {}
  }
}
```

---

## AI Agent Guidelines

**Agent**: Claude Code (claude-sonnet-4 recommended)

**The agent MUST**:
- Read `constitution.md` before starting any task
- Read the relevant `spec.md` and `plan.md` before implementing
- Implement exactly what `tasks.md` specifies — no scope creep
- Write tests alongside implementation, not after
- Mark tasks `[x]` in `tasks.md` only when all acceptance criteria pass
- Use async/await for all I/O operations (DB, HTTP, file I/O)
- Use Pydantic schemas for all API request/response validation
- Add structlog logging at every service boundary
- Stop and surface blockers rather than guessing

**The agent MUST NOT**:
- Add features not in the current task spec
- Change the tech stack without updating this constitution
- Skip tests to move faster
- Write business logic inside API route handlers
- Use `print()` — use `structlog` logger
- Hardcode API keys, model names, or configuration values
- Use synchronous DB calls in an async FastAPI context
- Commit secrets or credentials

**Ambiguity handling**: Stop and ask. Do not assume. Surface the ambiguity with a clear question.

---

## Multi-Tenancy Rules

- Every database row that belongs to a tenant **must** have a `tenant_id` foreign key
- ChromaDB collections are namespaced: `{tenant_id}_{collection_name}`
- Pinecone uses namespace per tenant
- API keys are tenant-scoped — one key = one tenant context
- No cross-tenant data leakage is acceptable under any circumstances
- Tenant isolation is enforced at the **adapter layer**, not in route handlers

---

## Security Baseline

- No secrets in code — use env vars loaded via `config.py` (Pydantic Settings)
- All user input validated at the API boundary via Pydantic schemas
- Auth required on all endpoints except `/health` and `/ready`
- File uploads: validate MIME type + extension, max 50MB, scan for zip bombs
- Dependencies pinned in `requirements.txt` and `package.json`
- Rate limiting: Redis-backed, per tenant, configurable

---

## Out of Scope (v1)

- Real-time collaboration (multiple users in same chat session)
- OAuth / SSO authentication (API key auth only in v1)
- Custom LLM fine-tuning or model hosting
- Mobile app
- Billing / subscription management
- Multi-language UI (English only)
- Image or audio document processing (text-based formats only: PDF, DOCX, TXT, CSV)

---

## Glossary

| Term | Definition |
|------|------------|
| Tenant | An isolated user/organization with their own document collections and API key |
| Collection | A named group of documents belonging to a tenant, stored as a ChromaDB/Pinecone namespace |
| Chunk | A text segment extracted from a document, embedded and stored in the vector store |
| Hybrid Search | Combining dense vector search (semantic) + BM25 sparse search, merged via RRF |
| RRF | Reciprocal Rank Fusion — algorithm to merge ranked lists from multiple retrievers |
| Reranking | Cohere cross-encoder pass over top-K hybrid results to re-score by semantic relevance |
| Citation | A reference in the LLM answer linking back to source document + page number |
| RAGAS | Evaluation framework measuring RAG pipeline quality: faithfulness, relevancy, correctness |
| Adaptive Chunking | Strategy that adjusts chunk size based on detected document type (FAQ vs report vs legal) |
| SSE | Server-Sent Events — used for streaming LLM token responses to the frontend |
