# Tasks: DocMind — Multi-Tenant RAG Platform
**Spec**: 001-docmind-core  
**Plan**: 001-docmind-core/plan.md

> **Instructions for Claude Code**: Read `constitution.md` and `specs/001-docmind-core/spec.md` before starting. Implement tasks in order. Mark `[x]` only when all acceptance criteria pass. Write tests alongside implementation. Stop and ask if anything is ambiguous.

---

## Phase 1 — Foundation (Get the skeleton running end-to-end)

### Task 001: Project Scaffold + Docker Compose
**Status**: [ ] Todo  
**Depends on**: none  
**Effort**: M

**Description**: Set up the complete project directory structure, Docker Compose configuration, and base configuration system. This is the foundation everything else builds on.

**What to create**:
- Full directory tree per `plan.md` (backend/, frontend/, infra/)
- `docker-compose.yml` with services: `backend`, `frontend`, `postgres`, `redis`, `chromadb`
- `backend/config.py` using Pydantic `BaseSettings` — all config from env
- `backend/main.py` — FastAPI app factory with lifespan, CORS, structlog
- `backend/database.py` — async SQLAlchemy engine + session factory
- `.env.example` with all required env vars documented
- `Makefile` with targets: `make dev`, `make test`, `make lint`, `make migrate`
- Root `README.md` — Quick Start section only (full README at end)

**Environment variables required** (all in `.env.example`):
```
POSTGRES_URL=postgresql+asyncpg://docmind:docmind@postgres:5432/docmind
REDIS_URL=redis://redis:6379/0
CHROMA_HOST=chromadb
CHROMA_PORT=8001
OPENAI_API_KEY=
COHERE_API_KEY=
VECTOR_STORE=chroma  # or pinecone
PINECONE_API_KEY=    # optional, for prod
PINECONE_ENV=        # optional
SECRET_KEY=          # for any signing needs
```

**Acceptance Criteria**:
- [ ] `docker compose up` starts all 5 services with no errors
- [ ] `GET /health` returns `{"status": "ok"}` from backend
- [ ] FastAPI docs available at `http://localhost:8000/docs`
- [ ] PostgreSQL, Redis, ChromaDB all reachable from backend container
- [ ] All env vars documented in `.env.example` with descriptions

**Files to create**:
- `docker-compose.yml`
- `backend/main.py`
- `backend/config.py`
- `backend/database.py`
- `backend/api/routes/health.py`
- `.env.example`
- `Makefile`
- `README.md` (skeleton)
- `backend/requirements.txt`

---

### Task 002: Database Migrations + ORM Models
**Status**: [ ] Todo  
**Depends on**: Task 001  
**Effort**: M

**Description**: Create all SQLAlchemy models and Alembic migrations for the full schema defined in `data-model.md`.

**What to create**:
- SQLAlchemy async models for: Tenant, Document, Chunk, Conversation, Message, QueryLog, EvalResult
- Alembic setup: `alembic.ini`, `migrations/env.py`, `migrations/versions/`
- Initial migration: `001_initial_schema.py` — all tables + indexes
- Model base class with `id` (UUID), `created_at`, `updated_at` auto-fields

**Acceptance Criteria**:
- [ ] `alembic upgrade head` runs successfully against a fresh Postgres instance
- [ ] All tables from `data-model.md` exist with correct columns and types
- [ ] All indexes from `data-model.md` are created
- [ ] `alembic downgrade -1` rolls back cleanly
- [ ] Models have proper relationships defined (lazy="selectin" for async)

**Files to create**:
- `backend/models/base.py`
- `backend/models/tenant.py`
- `backend/models/document.py`
- `backend/models/conversation.py`
- `backend/models/analytics.py`
- `backend/migrations/env.py`
- `backend/migrations/versions/001_initial_schema.py`
- `tests/unit/test_models.py`

---

### Task 003: Tenant Auth System
**Status**: [ ] Todo  
**Depends on**: Task 002  
**Effort**: M

**Description**: Implement tenant registration, API key generation, and the auth dependency that all protected routes will use.

**What to implement**:
- `POST /v1/auth/tenants` — creates tenant, generates API key (`dm_live_` prefix + 32 random chars), returns plaintext key once only
- API key stored as bcrypt hash in DB; prefix stored for fast lookup
- `GET /v1/auth/me` — returns tenant info from API key
- FastAPI dependency `get_current_tenant` — extracts `X-API-Key` header, looks up by prefix, verifies hash, returns Tenant
- Pydantic schemas for all request/response shapes

**Acceptance Criteria**:
- [ ] `POST /v1/auth/tenants` returns API key in response (shown once)
- [ ] `GET /v1/auth/me` with valid key returns tenant info
- [ ] Request with invalid key returns `401` with standard error schema
- [ ] Request with no key returns `401`
- [ ] Two tenants cannot use each other's keys
- [ ] API key is not stored in plaintext anywhere
- [ ] Unit tests for key generation, hashing, verification

**Files to create**:
- `backend/api/routes/auth.py`
- `backend/schemas/auth.py`
- `backend/core/auth.py` (key generation + verification logic)
- `backend/api/dependencies.py` (get_current_tenant dep)
- `tests/unit/test_auth.py`
- `tests/integration/test_auth_routes.py`

---

### Task 004: Document Parsers
**Status**: [ ] Todo  
**Depends on**: Task 002  
**Effort**: M

**Description**: Implement parsers for all four supported document types. Each parser takes raw file bytes and returns a list of `ParsedPage` objects (text + page number).

**Parsers to implement**:
- `pdf.py` — PyMuPDF (`fitz`): extract text per page, store page number
- `docx.py` — python-docx: extract paragraphs, assign pseudo page numbers (every 400 words = 1 page)
- `txt.py` — split on double newlines, page = every 400 words
- `csv.py` — pandas: convert each row to `"Column1: val1 | Column2: val2"` text

**Output shape**:
```python
@dataclass
class ParsedPage:
    text: str
    page_number: int
    word_count: int
```

**Acceptance Criteria**:
- [ ] PDF parser extracts text from a 10-page PDF correctly (no garbled text)
- [ ] DOCX parser extracts all paragraphs
- [ ] CSV parser converts rows to readable text strings
- [ ] Each parser returns `ParsedPage` list with correct page numbers
- [ ] Empty files return empty list (no exception)
- [ ] Malformed files raise `ParseError` (custom exception)
- [ ] Unit tests with real sample files (PDF, DOCX, TXT, CSV in `tests/fixtures/`)

**Files to create**:
- `backend/core/ingestion/parsers/base.py` (ParsedPage dataclass, ParseError)
- `backend/core/ingestion/parsers/pdf.py`
- `backend/core/ingestion/parsers/docx.py`
- `backend/core/ingestion/parsers/txt.py`
- `backend/core/ingestion/parsers/csv.py`
- `tests/unit/test_parsers.py`
- `tests/fixtures/sample.pdf` (small test PDF)
- `tests/fixtures/sample.docx`
- `tests/fixtures/sample.txt`
- `tests/fixtures/sample.csv`

---

### Task 005: Adaptive Chunker
**Status**: [ ] Todo  
**Depends on**: Task 004  
**Effort**: S

**Description**: Implement adaptive chunking that selects a strategy based on detected document type, then splits `ParsedPage` objects into `Chunk` objects.

**Strategies**:
- `faq`: 256 tokens, 32 overlap (short docs, many short Q&A sections)
- `report`: 512 tokens, 64 overlap (articles, business reports)
- `legal`: 1024 tokens, 128 overlap (contracts, dense legal text)
- `default`: 512 tokens, 64 overlap

**Detection heuristics** (simple, good enough):
- `legal`: avg sentence length > 25 words AND page count > 10
- `faq`: avg sentence length < 10 words OR "Q:" appears frequently
- `report`: everything else → default

**Output shape**:
```python
@dataclass
class Chunk:
    text: str
    page_number: int
    chunk_index: int
    document_id: str
    tenant_id: str
    token_count: int
```

**Acceptance Criteria**:
- [ ] Legal doc produces larger chunks (~1024 tokens) than FAQ doc (~256 tokens)
- [ ] Chunk overlap is correct (last N tokens of chunk i appear at start of chunk i+1)
- [ ] `chunk_index` is sequential starting from 0
- [ ] No empty chunks produced
- [ ] All source page numbers preserved in output chunks
- [ ] Unit tests for each strategy + detection logic

**Files to create**:
- `backend/core/ingestion/chunker.py`
- `tests/unit/test_chunker.py`

---

### Task 006: Embedder + Vector Store Interface
**Status**: [ ] Todo  
**Depends on**: Task 005  
**Effort**: M

**Description**: Implement the embedding logic and the abstract vector store interface with ChromaDB implementation.

**What to implement**:
- `embedder.py` — batch embed chunks via OpenAI `text-embedding-3-small`, max 100 per request, with retry/backoff
- `vectorstore/base.py` — `VectorStoreInterface` ABC
- `vectorstore/chroma.py` — ChromaDB implementation:
  - Collection naming: `{tenant_id}_{collection_name}`
  - Upsert: store text + metadata (doc_id, page_number, chunk_index, filename)
  - Query: return top-K results with scores + metadata
  - Delete: delete entire tenant namespace

**Acceptance Criteria**:
- [ ] 100 chunks embedded in a single batch call (not 100 individual calls)
- [ ] Embedder retries on OpenAI rate limit (max 3 retries, exponential backoff)
- [ ] ChromaDB upsert stores vectors with full metadata
- [ ] ChromaDB query returns results with `text`, `doc_id`, `page_number`, `score`
- [ ] Tenant A cannot query Tenant B's collection (namespace isolation enforced)
- [ ] Unit tests with OpenAI mocked, ChromaDB mocked

**Files to create**:
- `backend/core/ingestion/embedder.py`
- `backend/core/vectorstore/base.py`
- `backend/core/vectorstore/chroma.py`
- `tests/unit/test_embedder.py`
- `tests/unit/test_vectorstore_chroma.py`

---

### Task 007: Ingestion Pipeline + Upload API
**Status**: [ ] Todo  
**Depends on**: Task 003, Task 006  
**Effort**: L

**Description**: Wire together the full ingestion pipeline (parse → chunk → embed → store) and expose it via the upload API with async job tracking.

**What to implement**:
- `core/ingestion/pipeline.py` — orchestrates parse → chunk → embed → store, updates job status in Redis at each stage
- `POST /v1/documents/upload` — accepts multipart file, validates type/size, creates Document record, fires background task, returns job_id
- `GET /v1/documents/status/{job_id}` — reads from Redis, returns status + progress
- `GET /v1/documents` — paginated list of tenant's documents
- `DELETE /v1/documents/{document_id}` — soft delete: remove from vector store + mark deleted in DB

**Job status stages** (write to Redis at each):
```
queued → parsing (0.1) → chunking (0.3) → embedding (0.6) → storing (0.9) → ready (1.0)
```

**Acceptance Criteria**:
- [ ] Upload a PDF → get job_id immediately (< 500ms)
- [ ] Poll status endpoint → see progress advance through stages
- [ ] Final status = `ready` → document queryable
- [ ] Upload file > 50MB → 400 error
- [ ] Upload unsupported type → 400 error
- [ ] Delete document → removed from vector store + DB
- [ ] Integration test: upload → poll until ready → verify chunk count in DB

**Files to create**:
- `backend/core/ingestion/pipeline.py`
- `backend/api/routes/documents.py`
- `backend/schemas/documents.py`
- `tests/integration/test_document_upload.py`

---

## Phase 2 — RAG Core (The technical differentiator)

### Task 008: BM25 Sparse Retriever
**Status**: [ ] Todo  
**Depends on**: Task 007  
**Effort**: M

**Description**: Implement BM25 sparse retrieval over stored chunk texts. BM25 index is built from PostgreSQL chunk records and cached in Redis.

**What to implement**:
- `core/rag/bm25_index.py` — loads chunk texts from DB for a tenant+collection, builds `BM25Okapi` index, serializes to Redis
- Cache key: `bm25:{tenant_id}:{collection_name}`, TTL 1 hour
- Invalidate cache when new documents are added to collection
- Query: returns `list[SearchResult]` with chunk_id, text, page_number, score

**Acceptance Criteria**:
- [ ] BM25 index builds from DB correctly
- [ ] Query returns ranked results with scores
- [ ] Cache hit on second query (Redis read, no DB read)
- [ ] Cache invalidated after new document upload
- [ ] Unit tests with mocked DB + Redis

**Files to create**:
- `backend/core/rag/bm25_index.py`
- `backend/schemas/rag.py` (SearchResult schema)
- `tests/unit/test_bm25_index.py`

---

### Task 009: Hybrid Retriever (RRF Merge)
**Status**: [x] Done  
**Depends on**: Task 008  
**Effort**: S

**Description**: Implement the hybrid retriever that runs dense + sparse search in parallel and merges results using Reciprocal Rank Fusion.

**RRF formula**: `score(d) = Σ 1 / (k + rank_i(d))` where k=60

**What to implement**:
- `core/rag/retriever.py`
- Run dense (ChromaDB) and sparse (BM25) queries concurrently with `asyncio.gather`
- Apply RRF to produce a single merged, re-ranked list
- Return top-20 `SearchResult` objects

**Acceptance Criteria**:
- [ ] Dense and sparse queries run concurrently (not sequentially)
- [ ] RRF merge produces correct ordering (unit test with known inputs)
- [ ] Results contain deduped chunks (same chunk from both lists = one result, higher rank)
- [ ] Returns exactly top-20 results (or fewer if collection is small)
- [ ] Unit tests for RRF logic with hand-calculated expected output

**Files to create**:
- `backend/core/rag/retriever.py`
- `tests/unit/test_retriever.py`

---

### Task 010: Cohere Reranker
**Status**: [x] Done  
**Depends on**: Task 009  
**Effort**: S

**Description**: Implement Cohere cross-encoder reranking to re-score the top-20 hybrid results and return the best 5.

**What to implement**:
- `core/rag/reranker.py`
- Cohere client (async-wrapped if needed)
- Rerank top-20 → return top-5 `SearchResult` objects with updated scores
- Cache reranked results: `rerank:{sha256(query+chunk_ids)}`, TTL 30 min

**Acceptance Criteria**:
- [ ] Cohere API called with correct model (`rerank-english-v3.0`)
- [ ] Returns exactly 5 results (or fewer if input < 5)
- [ ] Cache hit skips Cohere call
- [ ] Unit tests with Cohere client mocked
- [ ] Result order matches Cohere's relevance scores

**Files to create**:
- `backend/core/rag/reranker.py`
- `tests/unit/test_reranker.py`

---

### Task 011: Conversation Memory
**Status**: [x] Done  
**Depends on**: Task 003  
**Effort**: S

**Description**: Implement Redis-backed conversation memory for multi-turn context.

**What to implement**:
- `core/rag/memory.py`
- LangChain `ConversationBufferWindowMemory(k=10)` stored in Redis
- Key: `conv:{tenant_id}:{conversation_id}`
- TTL: 24 hours (configurable via env `CONV_MEMORY_TTL_HOURS`)
- Create new conversation if no conversation_id provided
- Methods: `get_memory(tenant_id, conv_id)`, `save_turn(tenant_id, conv_id, human_msg, ai_msg)`

**Acceptance Criteria**:
- [ ] Memory persists across multiple API calls with same conversation_id
- [ ] Memory window is capped at 10 turns (older turns dropped)
- [ ] New conversation created when no conversation_id provided
- [ ] Memory TTL set correctly in Redis
- [ ] Tenant A cannot read Tenant B's conversation memory
- [ ] Unit tests with Redis mocked

**Files to create**:
- `backend/core/rag/memory.py`
- `tests/unit/test_memory.py`

---

### Task 012: LLM Generator + Citation Injection
**Status**: [x] Done  
**Depends on**: Task 010, Task 011  
**Effort**: M

**Description**: Implement the LLM generation step that builds the prompt with retrieved context and streams the response with citation markers.

**System prompt template** (hardcoded, but model + temperature configurable):
```
You are a helpful assistant answering questions from documents.
Use only the provided context to answer. Be precise and cite your sources.
When citing, use the format [SOURCE: filename, page N].
If the context doesn't contain the answer, say "I don't have enough information in the provided documents."

Context:
{context_block}

Conversation history:
{history}
```

**Citation injection**:
- Parse `[SOURCE: filename, page N]` markers from streamed output
- After stream completes, extract all citations into structured list
- Include citations as a final SSE event (type: "citations")

**Acceptance Criteria**:
- [ ] LLM response streams token-by-token via async OpenAI client
- [ ] System prompt includes retrieved context with source labels
- [ ] Conversation history included in prompt
- [ ] At least one citation extracted from response when context is relevant
- [ ] Final SSE event carries structured citations list
- [ ] Unit tests with OpenAI client mocked (AsyncMock)

**Files to create**:
- `backend/core/rag/generator.py`
- `backend/core/rag/prompts.py`
- `tests/unit/test_generator.py`

---

### Task 013: RAG Engine + Chat API (SSE)
**Status**: [x] Done  
**Depends on**: Task 012  
**Effort**: L

**Description**: Wire all RAG components into the engine and expose the streaming chat API.

**RAG Engine flow**:
```
query → embed query → [dense || sparse] → RRF → Cohere rerank
     → build prompt → GPT-5-mini stream → inject citations
     → save to conversation memory → log to QueryLog
```

**SSE event format**:
```
data: {"type": "token", "content": "The "}
data: {"type": "token", "content": "answer "}
data: {"type": "citations", "citations": [{"doc": "file.pdf", "page": 3, "excerpt": "..."}]}
data: {"type": "done", "conversation_id": "uuid", "tokens_used": 312, "latency_ms": 1840}
data: [DONE]
```

**Acceptance Criteria**:
- [ ] `POST /v1/chat/query` streams tokens via SSE
- [ ] First token arrives within 3 seconds
- [ ] Citations event sent after stream completes
- [ ] Conversation memory updated after each turn
- [ ] QueryLog record created for every query
- [ ] Integration test: upload doc → query → verify answer + citation
- [ ] Integration test: multi-turn conversation remembers previous messages

**Files to create**:
- `backend/core/rag/engine.py`
- `backend/api/routes/chat.py`
- `backend/schemas/chat.py`
- `tests/integration/test_chat.py`

---

## Phase 3 — Evaluation + Analytics

### Task 014: RAGAS Evaluation Pipeline
**Status**: [x] Done  
**Depends on**: Task 013  
**Effort**: M

**Description**: Implement the evaluation pipeline that generates synthetic Q&A pairs and measures RAG quality with RAGAS.

**Pipeline**:
1. Sample `n` chunks from the collection
2. Generate `n` Q&A pairs using GPT-5-mini (one Q per chunk)
3. Run the full RAG pipeline on each question
4. Pass (question, answer, contexts, ground_truth) to RAGAS
5. Store aggregate scores in `EvalResult` table

**Acceptance Criteria**:
- [ ] `POST /v1/evaluation/run` triggers async evaluation
- [ ] Returns eval_id immediately; evaluation runs in background
- [ ] Produces scores: faithfulness, answer_relevancy, context_precision, context_recall
- [ ] Results stored in DB with timestamp
- [ ] `GET /v1/evaluation/results` returns historical results
- [ ] Unit tests with RAGAS mocked (deterministic output)

**Files to create**:
- `backend/core/evaluation/ragas_pipeline.py`
- `backend/core/evaluation/test_generator.py`
- `backend/api/routes/evaluation.py`
- `backend/schemas/evaluation.py`
- `tests/unit/test_ragas_pipeline.py`

---

### Task 015: Analytics API
**Status**: [ ] Todo  
**Depends on**: Task 013  
**Effort**: S

**Description**: Expose per-tenant usage analytics from QueryLog data.

**Metrics to return**:
- `queries_per_day`: array of `{date, count}` for last N days
- `avg_latency_ms`: rolling average
- `total_tokens_used`: sum
- `top_documents`: top 5 documents by retrieval frequency
- `total_queries`: total count

**Acceptance Criteria**:
- [ ] `GET /v1/analytics/usage?days=30` returns all metrics
- [ ] Only returns data for the authenticated tenant
- [ ] Works correctly with 0 queries (returns empty arrays, 0 counts)
- [ ] Unit tests with mocked DB queries

**Files to create**:
- `backend/api/routes/analytics.py`
- `backend/schemas/analytics.py`
- `tests/unit/test_analytics.py`

---

## Phase 4 — Frontend

### Task 016: Next.js App Scaffold + Auth
**Status**: [ ] Todo  
**Depends on**: Task 003  
**Effort**: M

**Description**: Scaffold the Next.js 15 frontend with App Router, shadcn/ui, and API key authentication.

**What to create**:
- Next.js 15 project with TypeScript, Tailwind CSS, shadcn/ui
- Install: `recharts`, `react-dropzone`, `swr` (prompt-kit components are copy-pasted, not npm-installed)
- API client (`lib/api.ts`) — all HTTP calls with `X-API-Key` header injection
- Auth context — stores API key in memory (not localStorage per platform rules)
- `/login` page — API key input form, validates against `/v1/auth/me`
- Layout with sidebar nav: Documents | Chat | Evaluation

**Acceptance Criteria**:
- [ ] Login page accepts API key, stores in React context
- [ ] Invalid API key shows error message
- [ ] All pages redirect to `/login` if no API key in context
- [ ] Sidebar navigation works between all sections
- [ ] Dark mode supported via shadcn/ui theme

**Files to create**:
- `frontend/` (full Next.js scaffold)
- `frontend/app/(auth)/login/page.tsx`
- `frontend/app/dashboard/layout.tsx`
- `frontend/lib/api.ts`
- `frontend/lib/auth-context.tsx`

---

### Task 017: Document Management UI
**Status**: [ ] Todo  
**Depends on**: Task 016, Task 007  
**Effort**: M

**Description**: Build the document management page with drag-and-drop upload and live processing status.

**What to build**:
- `UploadZone` — react-dropzone, shows accepted file types, size limit
- Upload progress: polling `/documents/status/{job_id}` every 2s until `ready` or `failed`
- Stage indicator: `Parsing → Chunking → Embedding → Ready` with live stage highlight
- Document list table: filename, type, pages, chunks, status, upload date, delete button
- Delete confirmation dialog (shadcn AlertDialog)

**Acceptance Criteria**:
- [ ] Drag-and-drop file accepted, upload starts immediately
- [ ] Processing stages animate as they complete
- [ ] Document appears in list once status = `ready`
- [ ] Delete removes document from list immediately (optimistic update)
- [ ] Error state shown if upload fails with error message

**Files to create**:
- `frontend/app/dashboard/documents/page.tsx`
- `frontend/components/documents/UploadZone.tsx`
- `frontend/components/documents/ProcessingStatus.tsx`
- `frontend/components/documents/DocumentList.tsx`

---

### Task 018: Chat Interface with Streaming + Citations
**Status**: [ ] Todo  
**Depends on**: Task 017, Task 013  
**Effort**: L

**Description**: Build the streaming chat UI with citation cards — the centrepiece of the demo.

**What to build**:
- `ChatWindow` — prompt-kit chat primitives with custom SSE streaming hook
- `MessageBubble` — user (right) and assistant (left) messages, markdown rendered
- `StreamingDots` — animated typing indicator while streaming
- `CitationCard` — appears below each assistant message: doc name, page number, excerpt preview
- Conversation history persisted in React state for the session
- New conversation button (clears state)
- `lib/streaming.ts` — SSE stream reader that parses the token/citations/done event format

**Acceptance Criteria**:
- [ ] Query submitted → streaming begins within 3 seconds
- [ ] Tokens render one-by-one (not all at once after delay)
- [ ] Citation cards appear after stream completes
- [ ] Multi-turn: previous messages visible in chat history
- [ ] "New chat" clears conversation
- [ ] Error state shown if API returns error
- [ ] Looks polished — not like a tutorial project

**Files to create**:
- `frontend/app/dashboard/chat/page.tsx`
- `frontend/components/chat/ChatWindow.tsx`
- `frontend/components/chat/MessageBubble.tsx`
- `frontend/components/chat/CitationCard.tsx`
- `frontend/components/chat/StreamingDots.tsx`
- `frontend/lib/streaming.ts`

---

### Task 019: Evaluation Dashboard
**Status**: [ ] Todo  
**Depends on**: Task 018, Task 014  
**Effort**: M

**Description**: Build the RAGAS evaluation dashboard with score charts.

**What to build**:
- Score summary cards: faithfulness, answer relevancy, context precision, context recall (latest run)
- `ScoreTrendChart` — Recharts LineChart, one line per metric, X axis = date
- "Run Evaluation" button with loading state + estimated time warning ("~2 mins, ~20 GPT-5-mini calls")
- Historical results table: date, all 4 scores, sample size

**Acceptance Criteria**:
- [ ] Latest scores displayed as cards with colour coding (green >0.8, yellow 0.6-0.8, red <0.6)
- [ ] Trend chart renders with multiple data points
- [ ] "Run Evaluation" triggers pipeline and shows loading state
- [ ] Results auto-refresh after evaluation completes (polling)
- [ ] Empty state shown if no evaluations run yet

**Files to create**:
- `frontend/app/dashboard/evaluation/page.tsx`
- `frontend/components/evaluation/EvalDashboard.tsx`
- `frontend/components/evaluation/ScoreTrendChart.tsx`
- `frontend/components/evaluation/ScoreCard.tsx`

---

## Phase 5 — Polish + README

### Task 020: End-to-End Testing + Bug Fixes
**Status**: [ ] Todo  
**Depends on**: Task 019  
**Effort**: M

**Description**: Run the full system end-to-end, fix integration bugs, and write Playwright E2E tests.

**E2E test flows**:
1. Register tenant → login → upload PDF → wait for ready → query → verify streamed answer with citation
2. Upload DOCX → query → verify answer
3. Run evaluation → verify scores appear in dashboard
4. Multi-turn conversation: ask 3 follow-up questions, verify context maintained

**Acceptance Criteria**:
- [ ] All 4 E2E flows pass with zero manual intervention
- [ ] All spec acceptance criteria from `spec.md` checked off
- [ ] No console errors in frontend during normal use
- [ ] Backend logs clean (no unexpected errors or warnings)

**Files to create**:
- `tests/e2e/test_upload_query_flow.spec.ts`
- `tests/e2e/test_evaluation_flow.spec.ts`
- `tests/e2e/test_multiturn.spec.ts`

---

### Task 021: Architecture Diagram + Full README
**Status**: [ ] Todo  
**Depends on**: Task 020  
**Effort**: M

**Description**: Create the architecture diagram and write the full production-quality README that will be the face of the portfolio project.

**README sections** (in order):
1. **Header** — project name, badges (build, license, Python version, Docker)
2. **Demo** — GIF or screenshot of chat UI with citations visible
3. **Architecture** — embedded `docs/architecture.png`
4. **Features** — 8 key features with one-liner each
5. **Tech Stack** — table of all technologies
6. **Quick Start** — `git clone → cp .env.example .env → docker compose up` (3 steps)
7. **API Documentation** — key endpoints with curl examples
8. **Evaluation Results** — RAGAS scores table from a real run
9. **Extending DocMind** — how to add new doc types / swap vector DB
10. **License**

**Architecture diagram** (`docs/architecture.png`):
- Create using `diagrams` Python library or export from Excalidraw
- Show: frontend → FastAPI → RAG Core → vector store + PostgreSQL + Redis

**Acceptance Criteria**:
- [ ] README renders correctly on GitHub
- [ ] Quick Start works on a clean machine (tested)
- [ ] Architecture diagram is clear and professional
- [ ] Evaluation results show real RAGAS scores (not placeholder)
- [ ] All badge links work

**Files to create**:
- `README.md` (full version)
- `docs/architecture.png`

---

## Task Summary

| Task | Title | Phase | Effort | Status |
|------|-------|-------|--------|--------|
| 001 | Project Scaffold + Docker | Foundation | M | [ ] |
| 002 | DB Migrations + Models | Foundation | M | [ ] |
| 003 | Tenant Auth System | Foundation | M | [ ] |
| 004 | Document Parsers | Foundation | M | [ ] |
| 005 | Adaptive Chunker | Foundation | S | [ ] |
| 006 | Embedder + VectorStore | Foundation | M | [ ] |
| 007 | Ingestion Pipeline + API | Foundation | L | [ ] |
| 008 | BM25 Sparse Retriever | RAG Core | M | [ ] |
| 009 | Hybrid Retriever (RRF) | RAG Core | S | [x] |
| 010 | Cohere Reranker | RAG Core | S | [x] |
| 011 | Conversation Memory | RAG Core | S | [x] |
| 012 | LLM Generator + Citations | RAG Core | M | [x] |
| 013 | RAG Engine + Chat API | RAG Core | L | [x] |
| 014 | RAGAS Evaluation Pipeline | Evaluation | M | [x] |
| 015 | Analytics API | Evaluation | S | [ ] |
| 016 | Next.js Scaffold + Auth | Frontend | M | [ ] |
| 017 | Document Management UI | Frontend | M | [ ] |
| 018 | Chat Interface + Streaming | Frontend | L | [ ] |
| 019 | Evaluation Dashboard | Frontend | M | [ ] |
| 020 | E2E Testing + Bug Fixes | Polish | M | [ ] |
| 021 | Architecture Diagram + README | Polish | M | [ ] |
