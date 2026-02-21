# DocMind

Multi-Tenant RAG Platform — upload documents, query with AI, get cited answers.

## Quick Start

```bash
# 1. Clone and configure
git clone https://github.com/muaazdev/DocMind.git
cd DocMind
cp .env.example .env
# Fill in OPENAI_API_KEY and COHERE_API_KEY in .env

# 2. Start all services
docker compose up --build

# 3. Access
# Backend API:  http://localhost:8000/docs
# Frontend:     http://localhost:3000
# Health check: http://localhost:8000/health
```

## Services

| Service    | Port | Description               |
|------------|------|---------------------------|
| Backend    | 8000 | FastAPI API server         |
| Frontend   | 3000 | Next.js web app            |
| PostgreSQL | 5432 | Relational database        |
| Redis      | 6379 | Cache + job status         |
| ChromaDB   | 8001 | Vector store (dev)         |
