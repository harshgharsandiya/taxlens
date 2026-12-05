# TaxLens: GST Compliance Copilot (RAG)

TaxLens is an Indian GST compliance copilot built with Retrieval-Augmented Generation (CGST/IGST Acts, CGST Rules, Circulars, and Notifications).

## Architecture (Phase 1)

```text
curl / API Client
       │
       ▼
FastAPI AI Service (apps/ai)
  ├─ LLM Gateway (LiteLLM: Gemini / NVIDIA NIM / Kilo + local bge-small fallback)
  ├─ Ingestion (PyMuPDF -> structure-aware chunker -> ChromaDB + Postgres 16)
  ├─ Retrieval (Plain vector search in ChromaDB with metadata filters)
  ├─ Generation (Structured AnswerOut JSON + repair retry + quote-verified citations)
  └─ Eval (Recall@5, Recall@10, MRR, nDCG@10, p50/p95 latency)
```

## Quickstart

1. **Configure environment:**
   ```bash
   cp .env.example .env
   # Add your free-tier GEMINI_API_KEY / NVIDIA_API_KEY / KILO_API_KEY in .env
   ```

2. **Start infrastructure and AI service:**
   ```bash
   make up
   curl http://localhost:8000/health
   ```

3. **Add GST PDFs and ingest:**
   Place your downloaded GST PDFs (e.g., CGST Act 2017, IGST Act 2017, CGST Rules 2017) into `data/raw/`, then run:
   ```bash
   make ingest
   ```

4. **Ask a GST question:**
   ```bash
   curl -X POST http://localhost:8000/chat \
     -H "Content-Type: application/json" \
     -d '{"query":"What are the conditions for claiming ITC under Section 16?"}'
   ```

5. **Run baseline evaluation:**
   ```bash
   uv run --project apps/ai python eval/generate_golden.py
   make eval
   ```

## Ablation Table

| Config | Recall@5 | MRR | p95 Latency (ms) |
| :--- | :---: | :---: | :---: |
| Vector only (1,938 chunks, 25 unverified queries) | 0.8800 | 0.7193 | 1234.26 |
| BM25 only | _Phase 2_ | _Phase 2_ | _Phase 2_ |
| Hybrid (RRF) | _Phase 2_ | _Phase 2_ | _Phase 2_ |
| Hybrid + rerank | _Phase 2_ | _Phase 2_ | _Phase 2_ |
| Hybrid + rerank + Redis | _Phase 5_ | _Phase 5_ | _Phase 5_ |
