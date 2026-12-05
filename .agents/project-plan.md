# TaxLens: GST Compliance Copilot (RAG)

- Indian GST (CGST/IGST Acts, Rules, Circulars, Notifications, FAQs), with Income Tax
- The sources are public and free (cbic-gst.gov.in, gst.gov.in), so there are no licensing issues.
- Legal text is highly structured (Act → Chapter → Section → Rule), which makes chunking and citations meaningful.
- Questions are a mix of exact lookups ("Section 16(4)") and conceptual ones ("ITC on blocked credits"). That is the case where hybrid search beats pure vector search, so you can prove it with numbers.

- Corpus target: ~2,000-5,000 pages, giving ~8-15k chunks. That is big enough for real eval numbers.

## Architecture

```
Next.js (UI + BFF: auth, history, SSE proxy)
        │
        ▼
FastAPI AI service (Python)
  ├─ Router (small model): intent, in-scope check, filters, rewrite
  ├─ Retrieval: Chroma (vector) + BM25 → RRF fusion → Reranker
  ├─ Generator (large model): structured JSON + streaming + citations
  └─ Redis: embedding / retrieval / semantic cache, rate limit
Postgres: users, conversations, messages, feedback, eval runs, chunk metadata
```

1. LLM Gateway : LiteLLM (one interface for NVIDIA NIM, Gemini, Kilo's OpenAI-compatible endpoint, with fallbacks)
2. Embeddings : NVIDIA nv-embedqa or Gemini embedding (or local bge-small as fallback)
3. BM25 : bm25s index persisted to disk (chunk text lives in Postgres)
4. Fusion : Reciprocal Rank Fusion (RRF) with a tunable weight
5. Reranker : NVIDIA NIM rerank model, or local bge-reranker cross-encoder
6. Structured output : Pydantic + Instructor, with a repair retry
7. Observability : Langfuse (free, self-hosted) + per-stage timers

> Keep model IDs in config/models.yaml, not in code. Free tiers and model names change often, so check current availability before you start.

- Small/fast (Gemini Flash-Lite, or Llama 8B on NVIDIA): intent classification, in-scope check, metadata filter extraction, query rewriting.
- Large (Gemini Pro/Flash, or Llama 70B+ on NVIDIA): answer synthesis only.

## Features

1. Core (must-have)
   - Hybrid search (vector + BM25 + hybrid) with adjustable weights
   - Reranking: toggle, with top-N control.
   - Structured JSON outputs: validated against a schema
   - Streaming over SSE
   - Citation tracking: inline [1] markers, each verified against retrieved chunks, with a quote-exists check.
   - Evaluation pipeline retrieval accuracy, latency, and answer quality.

2. Frontend controls (settings drawer)
    - Retrieval mode: vector / keyword / hybrid
    - Alpha (vector vs BM25 weight), top-k, rerank on/off, rerank top-n
    - Query rewrite on/off, router on/off, cache on/off
    - Router model and generator model dropdowns, temperature
    - Filters: Act, year, doc type (Act / Rule / Circular / Notification)

3. "Show thinking": show a pipeline trace instead of raw chain-of-thought. It is deterministic, cheap, and good for interviews:

```
✓ Routed: type=section_lookup, in_scope=true (120ms, small model)
✓ Rewrote query → "ITC eligibility conditions Section 16 CGST"
✓ Vector: 20 hits (45ms) | BM25: 20 hits (8ms) | Fused: 28 unique
✓ Reranked → top 5 (210ms)
✓ Generating with model X...
```

4. Extra Features
    - Compare mode: run two configs side by side (e.g. vector-only vs hybrid+rerank) with a latency breakdown. This is the best demo feature.
    - Exact-section fast path: regex-detect "Section 16" or "Rule 36(4)" and do a direct metadata lookup, then merge with search results.
    - Guardrails: out-of-scope detection, a "not found in sources" refusal, and a professional-review disclaimer flag.
    - Feedback loop: thumbs up/down goes to Postgres, and bad answers become new eval cases.
    - Source viewer: click a citation to open the source chunk with the quote highlighted.
    - (Stretch) GST calculator tool (late-fee and interest calculation) via function calling.


## Ingestion

- Parse: PyMuPDF, with a regex pass on headings (Section \d+, Rule \d+).
- Chunk: structure-aware, one chunk per section or sub-section (max ~800 tokens, ~100 overlap if it splits)
- Contextual header: embed "CGST Act > Ch. V > Sec 16: Eligibility for ITC\n<text>". This noticeably improves retrieval.
- Metadata: act, chapter, section, doc_type, effective_date, source_url, chunk_id.


## API Contract

- Request: POST /chat/stream
```json
{
  "query": "Can I claim ITC if supplier hasn't filed GSTR-1?",
  "conversation_id": "uuid",
  "config": {
    "retrieval_mode": "hybrid",
    "alpha": 0.6, "top_k": 20,
    "rerank": true, "rerank_top_n": 5,
    "rewrite_query": true, "use_router": true, "use_cache": true,
    "filters": {"act": ["CGST"], "doc_type": ["act", "rule"]},
    "router_model": "gemini-flash-lite", "generator_model": "llama-70b",
    "temperature": 0.1
  }
}
```

SSE events: `step` (thinking trace), `token`, `citation`, `final` (full JSON), `metrics`, `error`


*Final JSON schema*
```js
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

- Order the JSON with answer first and parse it incrementally (partial-json-parser) so the UI streams text while the final output is still validated.

## Evaluation pipeline

- Dataset: 100-150 Q&A pairs in eval/datasets/golden.jsonl, each with gold chunk_ids
- Generate candidates with an LLM from random chunks, then manually verify at least 50. Cover all four question types: lookup, conceptual, multi-section, out-of-scope.


*Metrics*
- Retrieval: Recall@5/10, MRR, nDCG@10, Hit rate
- Generation: Faithfulness, answer relevancy (Ragas or LLM-judge), citation precision/recall
- System: p50/p95 latency per stage, tokens, cost, cache hit rate

**Ablation table** (the centerpiece of your README):

| Config | Recall@5 | MRR   | p95 latency |
| :---   | :---:    | :---: | :---:|
| Vector only               | | | |
| BM25 only                 | | | |
| Hybrid (RRF)              | | | |
| Hybrid + rerank           | | | |
| Hybrid + rerank + Redis   | | | |

`make eval` runs everything and writes `eval/reports/<timestamp>.md` and `.json`. CI runs a 20-question subset on each PR.

## Resume Bullet points

- "Built a hybrid RAG system (Chroma + BM25 + RRF + cross-encoder reranking) over 10k+ GST legal chunks, improving Recall@5 from X% to Y% over vector-only baseline."
- "Reduced p95 response latency by X% using a 3-layer Redis cache (embedding, retrieval, semantic), reaching Z% cache hit rate."
- "Cut LLM cost/latency by X% with small-model query routing and large-model reasoning."
- "Designed an automated evaluation pipeline (150 golden queries; Recall@k, MRR, nDCG, faithfulness, citation accuracy) integrated into CI."

## Clearn repo structure

```bash
taxlens/
├── apps/
│   ├── web/                       # Next.js (App Router, TS, Tailwind, shadcn/ui)
│   │   ├── app/(chat)/  app/api/  # BFF routes: auth, history, SSE proxy
│   │   ├── components/{chat,settings,thinking,citations,compare}/
│   │   └── lib/{db,sse,types}
│   └── ai/                        # FastAPI
│       ├── app/
│       │   ├── main.py
│       │   ├── api/               # chat.py, ingest.py, eval.py, health.py
│       │   ├── core/              # config, logging, telemetry
│       │   ├── llm/               # gateway.py (LiteLLM), router.py, prompts/
│       │   ├── ingestion/         # loaders, parsers, chunkers, pipeline
│       │   ├── retrieval/         # vector, bm25, hybrid (RRF), rerank, filters
│       │   ├── generation/        # context, schema, stream, citations
│       │   ├── cache/             # redis_cache, semantic_cache
│       │   └── db/
│       ├── tests/
│       └── pyproject.toml
├── eval/{datasets,metrics,reports}/ + run_eval.py
├── config/models.yaml
├── scripts/{download_sources.py, ingest.py}
├── infra/docker-compose.yml       # postgres, redis, chroma, ai, web
├── docs/{architecture.md, adr/, eval-results.md, assets/}
├── .github/workflows/ci.yml
├── Makefile  .env.example  README.md  LICENSE
```

*Repo hygiene*
- Gitignore `data/raw`.
- Use conventional commits.
- Run ruff + mypy + pytest on the Python side and eslint + tsc on the web side.
- Add pre-commit hooks.
- Put an architecture diagram, a demo GIF, and the ablation table at the top of the README.


## Roadmap
| Week | Build | Done when |
| :--- | :--- | :--- |
| **0** (2 days) | Monorepo, docker-compose (Postgres/Redis/Chroma), LiteLLM with 2 providers, download GST sources | `make up` works and an LLM call succeeds from FastAPI |
| **1** | Parse → structure-aware chunk → embed → Chroma. Plain vector RAG end-to-end. **Start the golden dataset** | You can ask a question via curl and get cited chunks |
| **2** | BM25, RRF hybrid, reranker, metadata filters, section fast path. First eval script | Ablation table has real numbers for vector / BM25 / hybrid / +rerank |
| **3** | Small-model router + rewrite, structured JSON, SSE streaming, citation validation, guardrails | Stream works and every citation maps to a retrieved chunk |
| **4** | Next.js: chat UI, thinking panel, settings drawer, citation viewer, history in Postgres, compare mode | Every setting changes the pipeline and shows in the trace |
| **5** | Redis (embedding, retrieval, semantic cache), rate limiting, Langfuse tracing, latency benchmarks (cold vs warm) | You have cache hit rate and before/after p50/p95 |
| **6** | Finish golden set (150), full eval report, CI, README, deploy, demo video | Resume bullets filled from your own report |

**Deploy (free):** web on Vercel, AI + DBs via docker-compose on an Oracle Cloud Always Free VM


## Build Order rules

- Build eval from week 1. Every later feature must be justified with a metric.
- Get plain vector RAG working end-to-end before adding anything.
- Add one feature at a time, and re-run eval after each one.
- Log state timings for day one. Latency claims need a baseline.
- Write a short ADR in docs/adr/ for each major choice (why RRF, why bm25s, why FastAPI + BFF). Interviewers love this.


