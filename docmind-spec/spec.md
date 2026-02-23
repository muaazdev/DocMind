# Spec: DocMind — Multi-Tenant RAG Platform
**ID**: 001  
**Status**: Approved  
**Branch**: 001-docmind-core

---

## Problem Statement

Businesses and developers frequently need to query large document collections using natural language — but existing solutions either require deep ML expertise to set up (build from scratch) or are generic SaaS tools that can't be customized (ChatPDF, etc.). There is no production-ready, open-source, multi-tenant RAG platform that demonstrates hybrid search, citation tracking, and evaluation in a single deployable system. This gap is what DocMind fills — and it's what clients on Upwork are paying $50+/hr for someone to build for them.

---

## Goals

1. Any user (tenant) can upload PDF, DOCX, TXT, or CSV files and immediately query them with natural language
2. Answers must be accurate, cited (source doc + page number), and streamed in real time
3. The system must support multiple isolated tenants — one user's data is never accessible to another
4. Search quality must exceed basic vector search through hybrid retrieval + Cohere reranking
5. The RAG pipeline quality must be measurable via a built-in RAGAS evaluation dashboard
6. The entire system must start with a single `docker compose up` command
7. The UI must look and feel like a professional SaaS product

---

## User Stories

**As a tenant (end user)**:
- I want to upload my documents so I can query them with natural language
- I want to see real-time streaming responses so I don't wait for a full answer
- I want every answer to show me exactly which document and page it came from
- I want to have multi-turn conversations with context memory so I don't repeat myself
- I want to see how my uploaded documents are being processed (progress status)

**As a developer/admin**:
- I want to register a new tenant and get an API key so users can be onboarded
- I want to see per-tenant usage analytics (queries/day, tokens used, top documents)
- I want to run an evaluation pipeline to measure RAG quality on any document collection
- I want to swap between ChromaDB (local) and Pinecone (prod) via a config change, not code change

---

## Functional Requirements

### Authentication & Tenancy
1. The system shall authenticate requests using an `X-API-Key` header
2. Each API key shall be scoped to exactly one tenant
3. The system shall enforce tenant isolation — no cross-tenant data access is possible
4. The system shall support creating, listing, and revoking tenant API keys

### Document Ingestion
5. The system shall accept uploads of PDF, DOCX, TXT, and CSV file types
6. The system shall reject files larger than 50MB or with unsupported MIME types
7. The system shall extract text from uploaded files using appropriate parsers
8. The system shall apply adaptive chunking based on detected document type:
   - FAQ / short docs → sentence-level chunks (~256 tokens)
   - Reports / articles → paragraph-level chunks (~512 tokens)
   - Legal / contracts → page-level chunks (~1024 tokens)
9. The system shall embed chunks using OpenAI `text-embedding-3-small`
10. The system shall store embeddings in the tenant's isolated vector store namespace
11. The system shall store chunk metadata (doc_id, page_number, chunk_index, source_filename) alongside vectors
12. The system shall process uploads asynchronously — return a `job_id` immediately, allow status polling
13. The system shall support listing and deleting documents per tenant

### Retrieval & Generation
14. The system shall perform hybrid search: dense vector search + BM25 sparse retrieval
15. The system shall merge hybrid results using Reciprocal Rank Fusion (RRF)
16. The system shall rerank the top-20 merged results using Cohere cross-encoder, returning top-5
17. The system shall generate answers using GPT-5-mini with retrieved chunks as context
18. The system shall stream the LLM response token-by-token via Server-Sent Events (SSE)
19. Every answer shall include citations: document name, page number, and a short excerpt
20. The system shall maintain per-conversation memory for multi-turn context (last 10 turns)

### Evaluation
21. The system shall support triggering a RAGAS evaluation run on a document collection
22. RAGAS shall measure: faithfulness, answer relevancy, context precision, context recall
23. The system shall store evaluation results in PostgreSQL for historical comparison
24. The system shall expose evaluation results via API and in the frontend dashboard

### Analytics
25. The system shall log every query: tenant_id, timestamp, tokens used, latency, doc_ids retrieved
26. The system shall expose per-tenant analytics: queries/day, avg latency, top queried documents

### Frontend
27. The system shall provide a login page (API key entry)
28. The system shall provide a document management page: upload zone, processing status, document list
29. The system shall provide a chat page: streaming chat UI with citation cards below each answer
30. The system shall provide an evaluation dashboard: RAGAS score charts over time

---

## Non-Functional Requirements

- **Latency**: First token streamed within 2 seconds of query submission (p95)
- **Upload processing**: Documents under 10 pages processed within 30 seconds
- **Tenant isolation**: No mechanism — even through API manipulation — to access another tenant's data
- **Availability**: Services restart automatically on crash (Docker restart policies)
- **Scalability**: Architecture must support horizontal scaling (stateless FastAPI workers)
- **Portability**: Runs on any machine with Docker installed, no cloud account required for local dev

---

## Acceptance Criteria

- [ ] A new tenant can register, get an API key, and upload a PDF in under 5 minutes
- [ ] Upload triggers async processing; job status is pollable and reaches "ready" state
- [ ] A natural language query returns a streamed answer with at least one citation
- [ ] Two tenants cannot access each other's documents under any circumstance
- [ ] Hybrid search + reranking returns more relevant results than pure vector search (verifiable via eval)
- [ ] RAGAS evaluation run completes and stores scores in DB
- [ ] Evaluation dashboard displays score trends with charts
- [ ] `docker compose up` starts all services from cold with no manual steps
- [ ] All API endpoints return proper error responses with the standard error schema
- [ ] Frontend chat UI streams responses in real time (no full-page wait)
- [ ] Citation cards show document name + page number for every answer

---

## Out of Scope (v1)

- Real-time collaboration between tenants
- OAuth / SSO (API key auth only)
- Image or audio document processing
- Custom LLM fine-tuning
- Billing / subscription management
- Mobile-responsive optimization

---

## Open Questions / Clarifications

| # | Question | Answer |
|---|----------|--------|
| 1 | ChromaDB or Pinecone as default? | ChromaDB for local/dev; Pinecone toggle via `VECTOR_STORE=pinecone` env var |
| 2 | Which OpenAI embedding model? | `text-embedding-3-small` (cost-efficient, 1536-dim) |
| 3 | Conversation memory strategy? | LangChain `ConversationBufferWindowMemory`, last 10 turns, stored in Redis |
| 4 | File storage for raw uploads? | Local filesystem in Docker volume (dev); S3-compatible path configurable for prod |
| 5 | Auth complexity? | API key only (no JWT, no OAuth) — simplicity is intentional for v1 |
| 6 | Frontend framework? | Next.js 15 App Router + shadcn/ui + prompt-kit (NOT Streamlit) |
