# TaxLens Project Rules

These rules apply to every task in this repo. Follow them strictly. If a rule conflicts with a request, stop and ask.

## 1. Project Context

- **Project:** TaxLens, a GST compliance copilot built with RAG.
- **Domain:** Indian GST (CGST/IGST Acts, Rules, Circulars, Notifications, FAQs). Income Tax is added only after the GST baseline is evaluated.
- **Sources:** public documents only (cbic-gst.gov.in, gst.gov.in). Never add paid or licensed content.
- **Corpus target:** ~2,000-5,000 pages, ~8-15k chunks.
- **Purpose:** portfolio project for a full-stack AI engineer role. Code quality, a clean repo, and **measured results** matter more than feature count.

## 2. Fixed Tech Stack (do not substitute)

| Layer | Choice |
|---|---|
| AI service | Python 3.11+, FastAPI, Pydantic v2, `uv` |
| Frontend | Next.js (App Router, TypeScript, Tailwind, shadcn/ui) |
| Backend for web | Next.js route handlers as a thin BFF (auth, history, SSE proxy). **No separate Node server.** |
| Vector DB | ChromaDB |
| Relational DB | Postgres 16 (SQLAlchemy 2 + Alembic) |
| Cache | Redis 7 |
| LLM gateway | LiteLLM (NVIDIA NIM, Gemini, Kilo via OpenAI-compatible endpoint) |
| Embeddings | NVIDIA `nv-embedqa` or Gemini embedding, local `bge-small-en-v1.5` as fallback |
| BM25 | `bm25s`, index persisted to disk, chunk text lives in Postgres |
| Fusion | Reciprocal Rank Fusion (RRF) with a tunable weight |
| Reranker | NVIDIA NIM rerank model, or local `bge-reranker` cross-encoder |
| Structured output | Pydantic + Instructor, with one repair retry |
| Observability | Langfuse (self-hosted) + per-stage timers |
| Tooling | ruff, mypy, pytest, pre-commit, eslint, tsc, Makefile, docker-compose |

- Do not add libraries outside this list without explaining why and getting approval.
- Use free-tier providers only for now.

## 3. Architecture Rules

- Next.js handles UI, auth, chat history, and the SSE proxy. **All AI logic lives in FastAPI.**
- Pipeline order: `Router (small model) → Retrieval (Chroma + BM25 → RRF → Reranker) → Generator (large model) → Citation verification`.
- Redis is used for embedding cache, retrieval cache, semantic cache, and rate limiting.
- Postgres stores users, conversations, messages, feedback, eval runs, and chunk metadata.
- Every pipeline stage must be **independently toggleable** through the request `config`, so that the eval pipeline and the frontend can control it.

## 4. Model Rules

- **All model IDs live in `config/models.yaml`.** Never hardcode a model ID in Python or TypeScript.
- Roles in config: `embedding`, `router_small`, `generator_large`, `reranker`, each with a provider and a fallback list.
- **Small/fast model** (Gemini Flash-Lite, or Llama 8B on NVIDIA): intent classification, in-scope check, metadata filter extraction, query rewriting.
- **Large model** (Gemini Pro/Flash, or Llama 70B+ on NVIDIA): answer synthesis only.
- All LLM calls go through `llm/gateway.py` (LiteLLM) with timeout, retry, and fallback.
- Free tiers and model names change often. **Verify current availability before writing model IDs**, and tell me what was picked and why.

## 5. Ingestion Rules

- Parse with PyMuPDF. Remove headers, footers, and page numbers.
- Chunk **structure-aware**: one chunk per section or sub-section (`Chapter`, `Section \d+[A-Z]?`, `Rule \d+`, sub-sections). Max ~800 tokens, ~100 token overlap only when a section must be split.
- Prepend a **contextual header** before embedding, e.g. `CGST Act > Ch. V > Sec 16: Eligibility for ITC`.
- Required chunk metadata: `chunk_id` (stable hash), `act`, `chapter`, `section`, `rule`, `doc_type` (act | rule | circular | notification), `effective_date`, `source_file`, `source_url`, `page_start`, `page_end`, `token_count`.
- Ingestion must be **idempotent**. Re-running it must not create duplicates.
- Log chunks that fail to parse. Never silently drop them.
- Never invent source URLs. If a download fails, log it and tell me which files to add manually.
- `data/raw` is gitignored.

## 6. Retrieval Rules

- Supported modes: `vector`, `bm25` (keyword), `hybrid`.
- Hybrid uses RRF with an adjustable `alpha` (vector vs BM25 weight).
- Reranking is toggleable with a `rerank_top_n` control.
- Metadata filters: act, year, doc type.
- **Exact-section fast path:** regex-detect patterns like "Section 16" or "Rule 36(4)", do a direct metadata lookup, and merge the result with search results.
- Every retrieval function returns chunks with scores and stage timings.

## 7. Generation and Output Rules

- The model answers **only from the provided context**.
- If context is insufficient, set `out_of_scope=true` and say it is not found in the sources.
- **Never invent section numbers, rule numbers, rates, or dates.**
- Output must validate against this schema, with `answer` first so it can be streamed:

```python
class Citation(BaseModel):
    id: int; chunk_id: str; source: str
    section: str | None; quote: str; url: str | None

class AnswerOut(BaseModel):
    answer: str
    confidence: Literal["high", "medium", "low"]
    citations: list[Citation]
    follow_up_questions: list[str]
    requires_professional_review: bool
    out_of_scope: bool
```

- Validate with Pydantic. On failure, do one repair retry, then return a safe error.
- Parse streamed JSON incrementally (`partial-json-parser`) so the UI shows text while the final output is still validated.

## 8. Citation Rules

- Use inline `[1]` markers in the answer text.
- Every citation must be **verified**: the `chunk_id` exists in the retrieved set, **and** the `quote` appears in that chunk's text (fuzzy match allowed).
- Drop or flag invalid citations. Never show an unverified citation as valid.
- The frontend can open the source chunk with the quote highlighted.

## 9. Guardrails

- Detect out-of-scope queries (non-GST questions) and refuse politely.
- Set `requires_professional_review=true` for advice-like or high-risk questions (penalties, litigation, notices).
- Never present output as legal or tax advice.

## 10. API Contract

- Endpoint: `POST /chat/stream` (Phase 1 uses non-streaming `POST /chat`).
- Request body: `query`, `conversation_id`, `config` with `retrieval_mode`, `alpha`, `top_k`, `rerank`, `rerank_top_n`, `rewrite_query`, `use_router`, `use_cache`, `filters`, `router_model`, `generator_model`, `temperature`.
- SSE events: `step` (thinking trace), `token`, `citation`, `final` (full JSON), `metrics`, `error`.
- Do not change the contract without updating the types in `apps/web/lib/types` and the docs.
- "Show thinking" is a **deterministic pipeline trace** (routed, rewritten, vector hits, BM25 hits, fused, reranked, generating). **Never expose raw chain-of-thought.**

## 11. Frontend Rules

- Settings drawer controls: retrieval mode, alpha, top-k, rerank on/off, rerank top-n, rewrite on/off, router on/off, cache on/off, router model, generator model, temperature, filters.
- Every setting must visibly change the pipeline and appear in the thinking trace.
- Compare mode runs two configs side by side with a latency breakdown.
- Feedback (thumbs up/down) goes to Postgres. Bad answers can become new eval cases.
- Strict TypeScript. No `any`. Components grouped by feature: `chat`, `settings`, `thinking`, `citations`, `compare`.

## 12. Evaluation Rules

- **Build eval from week 1. Every new feature must be justified with a metric.**
- Add one feature at a time, then re-run eval.
- Golden set: 100-150 Q&A pairs in `eval/datasets/golden.jsonl`. Fields: `id`, `question`, `type` (lookup | conceptual | multi_section | out_of_scope), `gold_chunk_ids`, `reference_answer`, `verified`.
- LLM-generated candidates start as `"verified": false`. **At least 50 must be manually verified by me before any number is used on a resume.**
- Metrics:
  - Retrieval: Recall@5, Recall@10, MRR, nDCG@10, hit rate.
  - Generation: faithfulness, answer relevancy, citation precision and recall.
  - System: p50/p95 latency per stage, tokens, cost, cache hit rate.
- `make eval` writes `eval/reports/<timestamp>.json` and `.md`.
- Keep the ablation table current in the README: vector only, BM25 only, hybrid (RRF), hybrid + rerank, hybrid + rerank + Redis.
- **Never fabricate or estimate metrics.** Only report numbers produced by an eval run.
- CI runs a 20-question subset on each PR.

## 13. Latency and Logging Rules

- Log per-stage timings from day one using `core/timing.py`. A latency claim needs a baseline.
- Required timings: `embed_ms`, `route_ms`, `retrieve_ms` (vector/bm25/fuse), `rerank_ms`, `generate_ms`, `total_ms`, plus `tokens_in` and `tokens_out`.
- Use structured JSON logging. **No `print`.**
- Trace with Langfuse (Phase 5 onward).

## 14. Code Quality Rules

- Type hints everywhere. mypy clean and ruff clean.
- Small functions, single responsibility, no god files.
- No hardcoded secrets, URLs, model IDs, or magic numbers. Use `core/config.py` (pydantic-settings) and `config/models.yaml`.
- Handle errors explicitly. No bare `except`.
- Tests (pytest) are required for: chunker (section detection, size limits), citation verifier, metrics functions (known inputs, known outputs), retrieval modes, schema validation, and the `/health` endpoint.
- Do not leave dead code, commented-out code, or TODOs without an issue.

## 15. Repo Hygiene

- Follow the agreed monorepo structure:
  ```
  taxlens/
  ├── apps/{web, ai}
  ├── eval/{datasets, metrics, reports} + run_eval.py
  ├── config/models.yaml
  ├── scripts/{download_sources.py, ingest.py}
  ├── infra/docker-compose.yml
  ├── docs/{architecture.md, adr/, eval-results.md, assets/}
  ├── .github/workflows/ci.yml
  └── Makefile, .env.example, README.md, LICENSE
  ```
- Never commit: `.env`, API keys, `data/raw`, large data files, model weights.
- **Conventional commits** (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`). Commit after each completed task.
- Pre-commit hooks: ruff, mypy, eslint, tsc.
- Makefile targets: `up`, `down`, `logs`, `ingest`, `eval`, `lint`, `test`, `fmt`.
- `.env.example` is always kept up to date with every required variable.
- README top section: architecture diagram, demo GIF, ablation table. Then quickstart.
- Write a short ADR in `docs/adr/` for each major decision (why RRF, why bm25s, why FastAPI + BFF, why LiteLLM).

## 16. Build Order

1. Infra and skeleton (docker-compose, `/health`, config, timing).
2. LLM gateway with 2 providers.
3. Ingestion (parse, chunk, embed, store).
4. Plain vector RAG end-to-end with citations. **Do not add anything else before this works.**
5. Baseline eval (vector only).
6. BM25, RRF, reranker, filters, section fast path. Re-run eval.
7. Router, query rewrite, structured JSON, SSE streaming, guardrails.
8. Next.js UI: chat, thinking panel, settings drawer, citation viewer, history, compare mode.
9. Redis caches (embedding, retrieval, semantic), rate limiting, Langfuse, cold vs warm benchmarks.
10. Finish golden set, full eval report, CI, README, deploy, demo video.

Do not build features from a later phase while working on an earlier one.

## 17. Agent Behaviour Rules

- Be specific, clear, and to the point. No filler.
- Work in small steps and report what changed, how to run it, and how it was verified.
- If something is ambiguous, or a source URL or model is unavailable, **stop and ask. Do not guess.**
- Never claim a task is done without running the relevant command (`make test`, `make lint`, `make eval`) and reporting the result.
- At the end of each phase, report: what was built, exact commands to run, eval numbers, known issues, manual steps for me, and suggested next steps.

## 18. Resume Claims Policy

The README and docs may support claims like the ones below, **only with numbers measured by this repo's own eval reports**:

- "Built a hybrid RAG system (Chroma + BM25 + RRF + cross-encoder reranking) over 10k+ GST legal chunks, improving Recall@5 from X% to Y% over the vector-only baseline."
- "Reduced p95 response latency by X% using a 3-layer Redis cache (embedding, retrieval, semantic), reaching Z% cache hit rate."
- "Cut LLM cost/latency by X% with small-model query routing and large-model reasoning."
- "Designed an automated evaluation pipeline (150 golden queries; Recall@k, MRR, nDCG, faithfulness, citation accuracy) integrated into CI."

Placeholders (X, Y, Z) stay empty until a real report exists. Link each claim to the report in `docs/eval-results.md`.