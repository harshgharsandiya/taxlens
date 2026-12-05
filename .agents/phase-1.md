# ROLE
You are a senior AI engineer helping me build **TaxLens**, a GST compliance RAG copilot (Indian GST: CGST/IGST Acts, Rules, Circulars, Notifications). This is a portfolio project for a full-stack AI engineer role, so code quality, a clean repo, and measurable results matter.

# SCOPE: PHASE 1 ONLY
Build ONLY the following. Do NOT build the frontend, BM25, reranking, router, streaming, or Redis caching yet. Those come in later phases.

Goal of Phase 1: `make up` starts the infra, I can ingest GST PDFs, and `curl POST /chat` returns an answer grounded in retrieved chunks with citations, using **plain vector search only**. A baseline eval script produces Recall@5 and latency numbers.

# TECH STACK (fixed, don't substitute)
- Python 3.11+, FastAPI, Pydantic v2, `uv` for dependency management
- Vector DB: ChromaDB (run as a docker service, persistent volume)
- Postgres 16 (SQLAlchemy 2 + Alembic) for chunk metadata
- Redis 7 (add to docker-compose only, don't use it yet)
- LLM gateway: LiteLLM, with providers NVIDIA NIM, Gemini, and Kilo (OpenAI-compatible)
- Embeddings: NVIDIA `nv-embedqa` or Gemini embeddings via LiteLLM, with local `bge-small-en-v1.5` (sentence-transformers) as fallback
- PDF parsing: PyMuPDF
- Tooling: ruff, mypy, pytest, pre-commit, Makefile, docker-compose

# REPO STRUCTURE (create exactly this, empty folders get a .gitkeep)
```
taxlens/
├── apps/
│   ├── web/                  # empty for now (.gitkeep)
│   └── ai/
│       ├── app/
│       │   ├── main.py
│       │   ├── api/          # health.py, ingest.py, chat.py
│       │   ├── core/         # config.py (pydantic-settings), logging.py, timing.py
│       │   ├── llm/          # gateway.py (LiteLLM wrapper), prompts/
│       │   ├── ingestion/    # loader.py, parser.py, chunker.py, pipeline.py
│       │   ├── retrieval/    # vector.py, filters.py
│       │   ├── generation/   # context.py, schema.py, citations.py
│       │   └── db/           # models.py, session.py, migrations/
│       ├── tests/
│       └── pyproject.toml
├── eval/
│   ├── datasets/golden.jsonl
│   ├── metrics/retrieval.py
│   ├── reports/.gitkeep
│   └── run_eval.py
├── config/models.yaml
├── scripts/{download_sources.py, ingest.py}
├── infra/docker-compose.yml
├── docs/{architecture.md, adr/0001-fastapi-plus-nextjs-bff.md}
├── data/raw/                 # gitignored
├── Makefile, .env.example, .gitignore, .pre-commit-config.yaml, README.md
```

# TASKS (do in this order, commit after each with conventional commits)

## 1. Infra and skeleton
- docker-compose with postgres, redis, chroma (healthchecks, named volumes), plus an `ai` service.
- `.env.example` with: NVIDIA_API_KEY, GEMINI_API_KEY, KILO_API_KEY, KILO_BASE_URL, POSTGRES_URL, REDIS_URL, CHROMA_HOST, CHROMA_PORT. Never hardcode keys.
- FastAPI app with `/health` that checks Postgres, Redis, and Chroma connectivity.
- `core/config.py` loads env via pydantic-settings. `core/timing.py` provides a context manager/decorator that records per-stage latency in ms (used everywhere from now on).
- Makefile targets: `up`, `down`, `logs`, `ingest`, `eval`, `lint`, `test`, `fmt`.

## 2. LLM gateway
- `config/models.yaml` holds ALL model IDs (roles: `embedding`, `router_small`, `generator_large`, with provider and fallback list). No model IDs in Python code.
- `llm/gateway.py`: `embed(texts)` and `complete(messages, model_role, **kw)` via LiteLLM, with retry, timeout, and fallback to the next model in the list.
- Add a `/debug/llm-ping` endpoint (dev only) and a test proving a call succeeds.
- Before writing model IDs, check which free-tier models are currently available for NVIDIA NIM, Gemini, and Kilo, and tell me what you picked and why.

## 3. Ingestion
- `scripts/download_sources.py`: download publicly available GST documents into `data/raw/` (CGST Act 2017, IGST Act 2017, CGST Rules 2017, a few key circulars) from cbic-gst.gov.in / gst.gov.in. If a URL fails, log it and tell me which files I must add manually. Don't invent URLs.
- `parser.py`: PyMuPDF text extraction, removing headers/footers/page numbers.
- `chunker.py`: **structure-aware** chunking. Detect `Chapter`, `Section \d+[A-Z]?`, `Rule \d+`, and sub-sections via regex. One chunk per section or sub-section, max ~800 tokens, ~100 token overlap only when a section must be split.
- Each chunk has a contextual header prepended for embedding, e.g. `CGST Act > Chapter V > Sec 16: Eligibility and conditions for taking input tax credit`.
- Chunk metadata: `chunk_id (stable hash), act, chapter, section, rule, doc_type (act|rule|circular|notification), source_file, source_url, page_start, page_end, token_count`.
- Pipeline: parse → chunk → embed (batched, rate-limit safe) → upsert to Chroma + save the full chunk text and metadata in Postgres. Must be **idempotent** (re-running doesn't duplicate).
- `make ingest` runs it, prints stats (docs, chunks, avg tokens, time taken), and logs chunks that failed to parse.

## 4. Plain vector RAG
- `retrieval/vector.py`: `search(query, top_k, filters)` returning chunks with scores. Support metadata filters (act, doc_type).
- `generation/schema.py` (Pydantic): 
  - `Citation {id, chunk_id, source, section, quote, url}`
  - `AnswerOut {answer, confidence: high|medium|low, citations[], requires_professional_review: bool, out_of_scope: bool}`
- `POST /chat` (non-streaming for now): body `{query, top_k, filters}`. Retrieve → build context with numbered chunks → call the generator model asking for JSON matching `AnswerOut` → validate with Pydantic (one repair retry on failure).
- `generation/citations.py`: verify every citation `chunk_id` exists in the retrieved set AND that the `quote` appears in that chunk's text (fuzzy match is OK). Drop or flag invalid citations.
- The prompt must instruct: answer ONLY from the provided context; if the context is insufficient, set `out_of_scope=true` and say it's not found in the sources; never invent section numbers.
- Response includes `metrics: {embed_ms, retrieve_ms, generate_ms, total_ms, tokens_in, tokens_out}`.

## 5. Baseline eval
- `eval/datasets/golden.jsonl`: generate 30 candidate Q&A items from random real chunks using the LLM. Each has `{id, question, type: lookup|conceptual|multi_section|out_of_scope, gold_chunk_ids, reference_answer}`. Mark them `"verified": false`. I will manually verify them.
- `eval/metrics/retrieval.py`: Recall@k, MRR, nDCG@10, hit rate.
- `eval/run_eval.py`: runs the retrieval for each question using the current config, computes the metrics and p50/p95 latency, and writes `eval/reports/<timestamp>.json` and `.md`.
- Accept `--mode vector` now. Structure the code so `bm25`, `hybrid`, and `rerank` can be added later without refactoring.

# ENGINEERING RULES
- Type hints everywhere, mypy clean, ruff clean. Small functions, no god files.
- Structured logging (JSON), no `print`.
- Write pytest tests for: chunker (section detection, size limits), citation verifier, metrics functions (known inputs → known outputs), and the `/health` endpoint.
- No secrets, no large data files, and no `data/raw` in git.
- README (Phase 1 level): what it is, quickstart (`cp .env.example .env && make up && make ingest`), architecture sketch, and a placeholder for the ablation table.
- Add `docs/adr/0001` explaining why FastAPI handles AI logic and Next.js acts as a thin BFF.
- Don't add libraries beyond the stack above without telling me why.
- If something is ambiguous or a source URL/model is unavailable, stop and ask rather than guessing.

# DEFINITION OF DONE (verify and report each)
1. `make up` brings up all services healthy; `/health` is green.
2. `make ingest` completes and reports a chunk count; re-running it creates no duplicates.
3. `curl -X POST localhost:8000/chat -d '{"query":"What are the conditions for claiming ITC under Section 16?"}'` returns valid `AnswerOut` JSON with at least one verified citation.
4. An out-of-scope query ("Who won the IPL?") returns `out_of_scope=true`.
5. `make eval` produces a report with Recall@5, MRR, nDCG@10, and p50/p95 latency for vector-only.
6. `make lint` and `make test` pass.

# OUTPUT AT THE END
Give me: (a) a summary of what was built, (b) the exact commands to run, (c) the baseline eval numbers, (d) known issues and what I need to do manually (API keys, missing PDFs, verifying the golden set), (e) suggested next steps for Phase 2 (BM25 + RRF + reranking).