# Technical Plan: DocMind — Multi-Tenant RAG Platform
**Spec**: 001-docmind-core  
**Status**: Approved

---

## Architecture Overview

```
┌──────────────────────────────────────────────────────────────────┐
│                     Next.js 15 Frontend                           │
│                                                                    │
│  /login    /dashboard    /dashboard/documents                      │
│  /dashboard/chat         /dashboard/evaluation                     │
│                                                                    │
│  shadcn/ui + prompt-kit + Recharts + Tailwind                     │
└────────────────────────────┬─────────────────────────────────────┘
                             │ REST + SSE
                             │ X-API-Key header on all requests
┌────────────────────────────▼─────────────────────────────────────┐
│                     FastAPI Backend  (:8000)                       │
│                                                                    │
│  POST /v1/auth/tenants           GET  /v1/analytics/usage         │
│  POST /v1/documents/upload       POST /v1/chat/query (SSE)        │
│  GET  /v1/documents              POST /v1/evaluation/run          │
│  DELETE /v1/documents/{id}       GET  /v1/evaluation/results      │
│  GET  /v1/documents/status/{job} GET  /v1/collections             │
└───────┬──────────────┬───────────────────────┬────────────────────┘
        │              │                       │
┌───────▼──────┐ ┌─────▼──────────┐ ┌─────────▼──────────┐
│  Ingestion   │ │   RAG Core     │ │  Evaluation Engine  │
│  Pipeline    │ │                │ │                     │
│              │ │ 1. Dense search│ │  RAGAS              │
│ Parse →      │ │ 2. BM25 sparse │ │  - Faithfulness     │
│ Chunk →      │ │ 3. RRF merge   │ │  - Answer Relevancy │
│ Embed →      │ │ 4. Cohere      │ │  - Context Precision│
│ Store        │ │    rerank      │ │  - Context Recall   │
│              │ │ 5. GPT-5-mini      │ │                     │
│ Async via    │ │    stream      │ │  Stores results →   │
│ BackgroundTask│ │ 6. Citation   │ │  PostgreSQL         │
└───────┬──────┘ │    inject      │ └─────────────────────┘
        │        └─────┬──────────┘
        │              │
┌───────▼──────────────▼────────────────────────────────────────────┐
│                        Storage Layer                               │
│                                                                    │
│  ChromaDB (:8001)     PostgreSQL (:5432)     Redis (:6379)        │
│  - Vector embeddings  - Tenants              - Session cache      │
│  - Per-tenant         - Documents            - Job status         │
│    namespaces         - Chunks (metadata)    - Rate limiting      │
│                       - Conversations        - Conv. memory       │
│                       - Messages                                   │
│                       - QueryLogs                                  │
│                       - EvalResults                                │
└────────────────────────────────────────────────────────────────────┘
```

---

## Tech Stack Decisions

| Layer | Choice | Rationale |
|---|---|---|
| API Framework | FastAPI | Async-native, Pydantic built-in, OpenAPI auto-docs, SSE support |
| Frontend | Next.js 15 App Router | RSC for dashboard, client components for streaming chat |
| Chat UI | prompt-kit | OpenAI-SDK-compatible, polished, free, not Streamlit |
| Embeddings | text-embedding-3-small | Cost-efficient, 1536-dim, OpenAI managed |
| Vector DB (dev) | ChromaDB | Zero-config, runs in Docker, no API key needed |
| Vector DB (prod) | Pinecone | Managed, scalable, namespace isolation per tenant |
| Reranking | Cohere rerank-english-v3.0 | Cross-encoder, higher precision than bi-encoder |
| Sparse retrieval | rank_bm25 | Pure Python, no infra needed, runs over stored chunk text |
| Merge strategy | RRF (Reciprocal Rank Fusion) | Parameter-free, robust across score scales |
| LLM | GPT-5-mini | Best quality/cost for RAG generation tasks |
| ORM | SQLAlchemy 2 async | Type-safe, async session, Alembic migrations |
| Eval | RAGAS 0.4+ | Standard RAG evaluation framework, LangChain compatible |
| Memory | Redis + LangChain ConversationBufferWindowMemory | Fast, tenant-isolated, configurable window |

---

## API Design

### Auth Routes
```
POST /v1/auth/tenants
  Body: { "name": "Acme Corp" }
  Response: { "tenant_id": "uuid", "api_key": "dm_live_xxxx", "name": "Acme Corp" }

GET /v1/auth/me
  Headers: X-API-Key
  Response: { "tenant_id": "uuid", "name": "Acme Corp", "created_at": "..." }
```

### Document Routes
```
POST /v1/documents/upload
  Headers: X-API-Key
  Body: multipart/form-data (file, collection_name?)
  Response: { "job_id": "uuid", "status": "processing", "filename": "..." }

GET /v1/documents/status/{job_id}
  Headers: X-API-Key
  Response: { "job_id": "uuid", "status": "processing|ready|failed", "progress": 0.75 }

GET /v1/documents
  Headers: X-API-Key
  Query: collection_name?, page?, limit?
  Response: { "documents": [...], "total": 42 }

DELETE /v1/documents/{document_id}
  Headers: X-API-Key
  Response: 204 No Content
```

### Chat Routes
```
POST /v1/chat/query  (SSE streaming)
  Headers: X-API-Key, Accept: text/event-stream
  Body: { "query": "What is...", "conversation_id": "uuid?", "collection_name": "default?" }
  Stream events:
    data: {"type": "token", "content": "The "}
    data: {"type": "token", "content": "answer "}
    data: {"type": "citations", "citations": [{"doc": "file.pdf", "page": 3, "excerpt": "..."}]}
    data: {"type": "done", "conversation_id": "uuid", "tokens_used": 312}
```

### Evaluation Routes
```
POST /v1/evaluation/run
  Headers: X-API-Key
  Body: { "collection_name": "default", "sample_size": 20 }
  Response: { "eval_id": "uuid", "status": "running" }

GET /v1/evaluation/results
  Headers: X-API-Key
  Query: limit?, before?
  Response: { "results": [{ "eval_id": "...", "faithfulness": 0.91, "answer_relevancy": 0.87, ... }] }
```

### Analytics Routes
```
GET /v1/analytics/usage
  Headers: X-API-Key
  Query: days=30
  Response: { "queries_per_day": [...], "avg_latency_ms": 1240, "top_documents": [...] }
```

---

## Component Breakdown

### Ingestion Pipeline (`core/ingestion/`)

**pipeline.py** — orchestrates the full flow:
1. Receive file bytes + metadata
2. Route to appropriate parser based on MIME type
3. Apply adaptive chunker (detect doc type → select strategy)
4. Batch embed chunks via OpenAI (max 100 chunks/request)
5. Store vectors in ChromaDB with metadata
6. Store document + chunk records in PostgreSQL
7. Update job status in Redis throughout

**chunker.py** — adaptive chunking:
```python
CHUNK_STRATEGIES = {
    "faq": {"size": 256, "overlap": 32},       # Short Q&A docs
    "report": {"size": 512, "overlap": 64},    # Articles, reports
    "legal": {"size": 1024, "overlap": 128},   # Contracts, legal
    "default": {"size": 512, "overlap": 64},
}
# Doc type detection: heuristics on page count + avg sentence length
```

**parsers/** — one parser per format:
- `pdf.py` → PyMuPDF, page-level text + page number metadata
- `docx.py` → python-docx, paragraph extraction
- `txt.py` → character splitting with sentence awareness
- `csv.py` → pandas, row-to-text conversion with column names

### RAG Core (`core/rag/`)

**engine.py** — main query pipeline:
```
query → embed query → [dense search || BM25 search] → RRF merge
     → Cohere rerank top-20 → top-5 chunks
     → build prompt with citations → GPT-5-mini stream
     → inject citation metadata into SSE stream
     → save to conversation memory
```

**retriever.py** — hybrid search:
- Dense: ChromaDB `.query()` with embedding, top-20
- Sparse: BM25Index over chunk texts (built on collection load, cached in Redis)
- RRF: `score = Σ 1/(k + rank_i)` where k=60 (standard)

**reranker.py** — Cohere:
```python
cohere_client.rerank(
    model="rerank-english-v3.0",
    query=query,
    documents=[chunk.text for chunk in candidates],
    top_n=5
)
```

**generator.py** — LLM generation:
- Build system prompt with citation instruction
- Inject retrieved chunks with doc/page labels
- Stream GPT-5-mini response via OpenAI async client
- Parse `[DOC:filename PAGE:n]` markers → structured citations

**memory.py** — conversation context:
- LangChain `ConversationBufferWindowMemory(k=10)`
- Stored in Redis with key `conv:{tenant_id}:{conversation_id}`
- TTL: 24 hours (configurable)

### Evaluation (`core/evaluation/`)

**ragas_pipeline.py**:
1. Synthetic Q&A generation from chunks (GPT-5-mini)
2. Run RAG pipeline on each question
3. Evaluate with RAGAS metrics
4. Store results in `eval_results` table

### Vector Store Abstraction (`core/vectorstore/`)

```python
class VectorStoreInterface(ABC):
    async def upsert(self, chunks: list[Chunk], tenant_id: str) -> None: ...
    async def query(self, embedding: list[float], tenant_id: str, top_k: int) -> list[SearchResult]: ...
    async def delete_collection(self, tenant_id: str, collection: str) -> None: ...
```

Toggle via env: `VECTOR_STORE=chroma` or `VECTOR_STORE=pinecone`

### Frontend Components

**ChatWindow** (prompt-kit + custom):
- `useChat` hook wiring to SSE endpoint
- Token-by-token rendering
- Citation cards auto-rendered below each assistant message

**UploadZone**:
- react-dropzone for drag-and-drop
- Progress bar polling `/documents/status/{job_id}` every 2s
- Inline status: `Parsing → Chunking → Embedding → Ready`

**EvalDashboard**:
- Recharts `LineChart` for score trends over time
- Score breakdown cards: faithfulness, relevancy, precision, recall
- "Run Evaluation" button with loading state

---

## Integration Points

| Service | Purpose | SDK |
|---|---|---|
| OpenAI | Embeddings + GPT-5-mini generation | `openai` Python SDK (async) |
| Cohere | Cross-encoder reranking | `cohere` Python SDK |
| ChromaDB | Local vector storage | `chromadb` Python SDK |
| Pinecone | Production vector storage | `pinecone` SDK |
| PostgreSQL | Relational metadata | SQLAlchemy 2 async |
| Redis | Cache + memory + job queue | `redis-py` async |

---

## Security Considerations

- API keys stored as `bcrypt` hash in DB, prefix-checked for fast lookup (`dm_live_` prefix)
- Tenant ID injected by auth dependency — never trusted from request body
- File uploads: MIME type validated server-side (not just extension), max 50MB enforced
- Vector store queries scoped by `tenant_id` namespace — not passable by client
- CORS: configured explicitly, not wildcard in production
- Rate limiting: 100 requests/minute per API key via Redis token bucket

---

## Testing Strategy

| Component | Test Type | What's Tested |
|---|---|---|
| Parsers | Unit | Text extraction accuracy per format |
| Chunker | Unit | Chunk sizes, overlap, strategy selection |
| Retriever | Unit + Integration | RRF merge logic, ChromaDB query mocked |
| Reranker | Unit | Cohere client mocked, result ordering |
| Generator | Unit | Prompt construction, citation injection |
| API routes | Integration | Full request/response cycle with test DB |
| Auth | Integration | Valid/invalid/expired keys, cross-tenant rejection |
| Ingestion pipeline | Integration | Upload → DB record + vector store entry |
| Frontend | E2E (Playwright) | Upload flow, chat flow, citation rendering |

---

## Risks & Mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| OpenAI rate limits during bulk embedding | Medium | Exponential backoff + batch size limits (100 chunks/req) |
| ChromaDB performance on large collections | Low (portfolio scale) | Noted in README; Pinecone for prod |
| RAGAS evaluation cost (GPT-5-mini calls) | Medium | Sample size configurable, default 20 Q&A pairs |
| Cohere rerank latency adding to p95 | Medium | Cache reranked results per query+collection hash |
| BM25 index rebuild cost on large docs | Low | Build once on collection load, persist in Redis |
