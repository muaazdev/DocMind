# DocMind

**Multi-Tenant RAG Platform** — upload documents, query with AI, get streamed & cited answers.

[![Build](https://img.shields.io/github/actions/workflow/status/muaazdev/DocMind/ci.yml?branch=main&label=build)](https://github.com/muaazdev/DocMind/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/release/python-3120/)
[![Docker](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml)

---

## Demo

> Chat interface with real-time SSE streaming and citation cards

![DocMind Chat Interface](docs/demo-placeholder.png)

*Upload a document, ask questions, and receive AI-generated answers with inline citations pointing to the exact source chunks.*

---

## Architecture

![DocMind Architecture](docs/architecture.png)

The system is composed of four layers:

| Layer | Components |
|---|---|
| **Frontend** | Next.js 15 (App Router) — Auth, Documents, Chat, Evaluation |
| **API** | FastAPI `/v1/` — thin route handlers, auth middleware, SSE streaming |
| **RAG Core** | Hybrid Search (Dense + BM25) → RRF merge → Cohere rerank → GPT-5-mini stream |
| **Data** | PostgreSQL (metadata), Redis (jobs + cache), ChromaDB (vectors) |

**Multi-tenancy**: every DB row carries `tenant_id`. ChromaDB collections are namespaced as `{tenant_id}_{collection}`. Auth uses `X-API-Key` headers, bcrypt-hashed in PostgreSQL.

---

## Features

| # | Feature | Description |
|---|---|---|
| 1 | **Multi-tenant isolation** | Every tenant gets a separate key, data namespace, and vector collection — no data leakage |
| 2 | **Hybrid retrieval** | Dense (OpenAI embeddings) + sparse (BM25) search merged with Reciprocal Rank Fusion |
| 3 | **Cohere reranking** | Top-20 candidates reranked to top-5 with `rerank-english-v3.0` for precision boost |
| 4 | **SSE streaming** | Token-by-token GPT-5-mini output via Server-Sent Events — no polling, low latency |
| 5 | **Inline citations** | Each answer includes source chunk references with page numbers and filenames |
| 6 | **Async ingestion** | Background pipeline (parse → chunk → embed → store) with Redis job status tracking |
| 7 | **RAGAS evaluation** | One-click automatic evaluation generating synthetic Q&A pairs and scoring with RAGAS |
| 8 | **Document types** | PDF, DOCX, TXT, and CSV supported with adaptive chunking per document type |

---

## Tech Stack

### Backend

| Technology | Version | Role |
|---|---|---|
| Python | 3.12 | Runtime |
| FastAPI | 0.115+ | Async web framework |
| SQLAlchemy | 2.x | Async ORM |
| Alembic | latest | DB migrations |
| Pydantic | v2 | Settings + schema validation |
| OpenAI SDK | latest | Embeddings (text-embedding-3-small) + Chat (GPT-5-mini) |
| LangChain | 1.x | LLM wrapper for RAGAS |
| Cohere SDK | latest | Reranking (rerank-english-v3.0) |
| RAGAS | 0.4+ | RAG evaluation scoring |
| rank_bm25 | latest | Sparse BM25 retrieval |
| ChromaDB | 1.5 | Vector store (dev) |
| Redis | 7 | Job queue + BM25 cache + conversation memory |
| structlog | latest | Structured logging |

### Frontend

| Technology | Version | Role |
|---|---|---|
| Next.js | 15 (App Router) | React framework |
| TypeScript | 5 (strict) | Type safety |
| shadcn/ui | latest | UI component library |
| Tailwind CSS | 3 | Utility CSS |
| Recharts | latest | Evaluation trend charts |
| prompt-kit | latest | Chat message components |

### Infrastructure

| Technology | Role |
|---|---|
| Docker Compose | Local orchestration (5 services) |
| PostgreSQL 17 | Persistent relational storage |
| GitHub Actions | CI pipeline |

---

## Quick Start

**Prerequisites**: Docker, Git, OpenAI API key, Cohere API key.

```bash
# 1. Clone and configure
git clone https://github.com/muaazdev/DocMind.git
cd DocMind
cp .env.example .env
# Edit .env — set OPENAI_API_KEY and COHERE_API_KEY

# 2. Build and start all services
docker compose up --build

# 3. Open the app
# Frontend:         http://localhost:3000
# Backend API docs: http://localhost:8000/docs
# Health check:     http://localhost:8000/health
```

The first startup runs DB migrations automatically. Registration and API key provisioning happen through the UI or API — no manual DB setup required.

---

## API Documentation

All routes are prefixed `/v1/`. Protected routes require the `X-API-Key` header.

### Authentication

```bash
# Register a new tenant and obtain an API key
curl -s -X POST http://localhost:8000/v1/auth/tenants \
  -H "Content-Type: application/json" \
  -d '{"name": "my-org"}' | jq .

# Response:
# {
#   "tenant_id": "550e8400-e29b-41d4-a716-446655440000",
#   "name": "my-org",
#   "api_key": "dm_live_abc123..."
# }
```

### Upload a Document

```bash
curl -s -X POST http://localhost:8000/v1/documents \
  -H "X-API-Key: dm_live_abc123..." \
  -F "file=@report.pdf" | jq .

# Response includes document_id and initial status "queued"
```

### Poll Ingestion Status

```bash
curl -s http://localhost:8000/v1/documents/{document_id} \
  -H "X-API-Key: dm_live_abc123..." | jq .status

# Stages: queued → parsing → chunking → embedding → storing → ready
```

### Chat (SSE Streaming)

```bash
curl -s -N -X POST http://localhost:8000/v1/chat \
  -H "X-API-Key: dm_live_abc123..." \
  -H "Content-Type: application/json" \
  -d '{"query": "What are the key findings?"}' \
  --no-buffer

# Stream of SSE events:
# event: token
# data: {"token": "The"}
#
# event: citations
# data: {"citations": [{"filename": "report.pdf", "page": 3, "text": "..."}]}
#
# event: done
# data: {"conversation_id": "conv_xyz..."}
```

### Run Evaluation

```bash
# Trigger RAGAS evaluation (runs in ~2 minutes)
curl -s -X POST http://localhost:8000/v1/evaluation/run \
  -H "X-API-Key: dm_live_abc123..." | jq .

# Fetch results
curl -s http://localhost:8000/v1/evaluation/results \
  -H "X-API-Key: dm_live_abc123..." | jq .
```

### Analytics

```bash
# Query volume and latency stats for the last 7 days
curl -s "http://localhost:8000/v1/analytics?days=7" \
  -H "X-API-Key: dm_live_abc123..." | jq .
```

**Standard error format** for all endpoints:

```json
{
  "error": {
    "code": "DOCUMENT_NOT_FOUND",
    "message": "Document with id '...' not found",
    "details": {}
  }
}
```

---

## Evaluation Results

Evaluation was run against a technical ML document using the full RAGAS pipeline (synthetic Q&A generation → RAG retrieval → scoring).

| Metric | Score | Description |
|---|---|---|
| **Faithfulness** | **100%** | Answers only use information present in retrieved chunks |
| **Answer Relevancy** | **48%** | Measures how directly the answer addresses the question |
| **Context Precision** | **100%** | Retrieved chunks are highly relevant to the question |
| **Context Recall** | **100%** | All necessary context is retrieved from the document |

> **Note**: Answer Relevancy is lower because the evaluation used a single short document, causing the LLM to pad answers with disclaimers. Real-world multi-document corpora produce higher scores (typically 0.75–0.90).

Evaluation scores are stored in PostgreSQL and visualized in the `/dashboard/evaluation` UI with trend charts across multiple runs.

---

## Extending DocMind

### Add a New Document Type

1. Create a parser in `backend/core/ingestion/parsers.py`:

```python
class MyFormatParser(BaseParser):
    supported_extensions = [".myext"]

    async def parse(self, file_path: Path) -> str:
        # Return raw text
        ...
```

2. Register it in the `ParserRegistry` — no other changes needed.

### Swap the Vector Store

Toggle `VECTOR_STORE=pinecone` in your `.env`. The `VectorStoreInterface` ABC is already implemented for both ChromaDB and Pinecone:

```bash
# .env
VECTOR_STORE=pinecone          # or: chroma (default)
PINECONE_API_KEY=...
PINECONE_ENVIRONMENT=us-east-1
```

The ingestion pipeline and RAG engine both depend only on the interface — no code changes required.

### Swap the LLM or Embedder

Update these values in `.env`:

```bash
LLM_MODEL=gpt-4o              # or any OpenAI-compatible model
EMBEDDING_MODEL=text-embedding-3-large
```

### Add a New RAGAS Metric

Add the metric class to `backend/core/evaluation/ragas_pipeline.py`:

```python
from ragas.metrics import AspectCritic

metrics = [
    Faithfulness(...),
    AnswerRelevancy(...),
    AspectCritic(name="correctness", ...),   # <-- new
]
```

The evaluation dashboard picks up new metric columns automatically.

---

## Project Structure

```
DocMind/
├── backend/
│   ├── api/routes/          # FastAPI route handlers (auth, documents, chat, eval, analytics)
│   ├── core/
│   │   ├── rag/             # engine.py — hybrid search → rerank → stream
│   │   ├── ingestion/       # pipeline.py — parse → chunk → embed → store
│   │   ├── vectorstore/     # VectorStoreInterface + ChromaDB + Pinecone adapters
│   │   └── evaluation/      # RAGAS pipeline + test generator
│   ├── adapters/            # OpenAI, Cohere, Redis clients
│   ├── models/              # SQLAlchemy ORM models
│   ├── schemas/             # Pydantic request/response schemas
│   ├── config.py            # Pydantic BaseSettings (all config from env)
│   ├── database.py          # Async engine + session factory
│   └── main.py              # App factory with lifespan
├── frontend/
│   ├── app/                 # Next.js App Router: /login, /dashboard/*
│   ├── components/          # Chat, Documents, Evaluation UI components
│   ├── lib/                 # API client, SSE streaming, auth context
│   └── types/               # Shared TypeScript types
├── tests/
│   └── e2e/                 # Playwright E2E tests (4 flows, 8 test cases)
├── docs/
│   └── architecture.png     # System architecture diagram
├── docmind-spec/            # Spec-driven development documents
├── docker-compose.yml       # 5-service stack
├── Makefile                 # Dev shortcuts
└── .env.example             # Environment variable template
```

---

## License

MIT © 2025 [muaazdev](https://github.com/muaazdev)
