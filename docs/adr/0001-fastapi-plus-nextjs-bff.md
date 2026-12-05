# ADR 0001: FastAPI AI Service + Next.js Thin BFF

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

TaxLens requires a web UI (chat, settings drawer, citation viewer, compare mode) backed by a Python RAG pipeline (PyMuPDF, ChromaDB, LiteLLM, BM25, cross-encoder reranking, and evaluation).

## Decision

Keep **all AI, retrieval, ingestion, and evaluation logic in FastAPI** (`apps/ai`), while **Next.js** (`apps/web`, added in a later phase) acts only as a thin Backend-for-Frontend (BFF) handling auth, chat history persistence, and SSE proxying.

## Consequences

- **Pros:**
  - Single language (Python) for PDF parsing, embeddings, retrieval, and eval.
  - FastAPI service can be evaluated and tested independently via CLI/curl/pytest.
  - Clean separation between UI state and AI pipeline orchestration.
- **Cons:**
  - Two runtimes in production (`web` + `ai`), mitigated by Docker Compose and a shared typed API contract.
