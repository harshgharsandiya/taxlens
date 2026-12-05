# TaxLens Architecture (Phase 1)

```text
Client / curl
      │
      ▼
FastAPI AI Service (apps/ai)
  ├─ GET  /health           -> Postgres, Redis, ChromaDB checks
  ├─ GET  /debug/llm-ping   -> Dev-only LLMGateway smoke check
  ├─ POST /ingest           -> PyMuPDF -> structure-aware chunker -> Embed -> Chroma + Postgres
  └─ POST /chat             -> Embed -> Chroma vector search -> Generator JSON -> Citation verifier
```

## Storage

- **ChromaDB:** Vector embeddings + filterable metadata (`act`, `doc_type`, `section`, `rule`).
- **PostgreSQL 16:** Full chunk text and structured metadata (`chunks` table via SQLAlchemy 2 + Alembic).
- **Redis 7:** Provisioned in Docker Compose for Phase 5 caching and rate limiting.
