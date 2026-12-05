from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.timing import timed_stage
from app.db.models import ChunkRecord
from app.db.session import ensure_tables, session_scope
from app.ingestion.chunker import ChunkData, chunk_pages
from app.ingestion.loader import discover_pdfs
from app.ingestion.parser import extract_pdf_pages
from app.llm.gateway import LLMGateway

logger = get_logger(__name__)

COLLECTION_NAME = "taxlens_gst"


@dataclass
class IngestStats:
    """Summary statistics from an ingestion run."""

    docs: int
    chunks: int
    avg_tokens: float
    failed_chunks: int
    time_taken_ms: float


def get_chroma_collection(settings: Settings) -> Any:
    """Connect to ChromaDB and return the taxlens_gst collection."""
    client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def _upsert_postgres(chunks: list[ChunkData], postgres_url: str) -> None:
    if not chunks:
        return
    with session_scope(postgres_url) as session:
        for chunk in chunks:
            stmt = pg_insert(ChunkRecord).values(
                chunk_id=chunk.chunk_id,
                act=chunk.act,
                chapter=chunk.chapter,
                section=chunk.section,
                rule=chunk.rule,
                doc_type=chunk.doc_type,
                effective_date=chunk.effective_date,
                source_file=chunk.source_file,
                source_url=chunk.source_url,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                token_count=chunk.token_count,
                contextual_header=chunk.contextual_header,
                text=chunk.text,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=[ChunkRecord.chunk_id],
                set_={
                    "act": stmt.excluded.act,
                    "chapter": stmt.excluded.chapter,
                    "section": stmt.excluded.section,
                    "rule": stmt.excluded.rule,
                    "doc_type": stmt.excluded.doc_type,
                    "effective_date": stmt.excluded.effective_date,
                    "source_file": stmt.excluded.source_file,
                    "source_url": stmt.excluded.source_url,
                    "page_start": stmt.excluded.page_start,
                    "page_end": stmt.excluded.page_end,
                    "token_count": stmt.excluded.token_count,
                    "contextual_header": stmt.excluded.contextual_header,
                    "text": stmt.excluded.text,
                },
            )
            session.execute(stmt)


def _upsert_chroma(
    collection: Any,
    chunks: list[ChunkData],
    embeddings: list[list[float]],
) -> None:
    if not chunks:
        return
    metadatas: list[dict[str, str | int]] = []
    for chunk in chunks:
        meta: dict[str, str | int] = {
            "act": chunk.act,
            "doc_type": chunk.doc_type,
            "source_file": chunk.source_file,
            "page_start": chunk.page_start,
            "page_end": chunk.page_end,
            "token_count": chunk.token_count,
            "contextual_header": chunk.contextual_header,
        }
        if chunk.chapter:
            meta["chapter"] = chunk.chapter
        if chunk.section:
            meta["section"] = chunk.section
        if chunk.rule:
            meta["rule"] = chunk.rule
        if chunk.source_url:
            meta["source_url"] = chunk.source_url
        metadatas.append(meta)

    collection.upsert(
        ids=[c.chunk_id for c in chunks],
        embeddings=embeddings,
        documents=[c.text for c in chunks],
        metadatas=metadatas,
    )


def ingest_directory(
    raw_dir: Path = Path("data/raw"),
    batch_size: int = 16,
    settings: Settings | None = None,
) -> IngestStats:
    """Run full idempotent ingestion over all PDFs in raw_dir."""
    cfg = settings or get_settings()
    timings: dict[str, float] = {}

    with timed_stage("ingest_total_ms", timings):
        ensure_tables(cfg.postgres_url)
        docs = discover_pdfs(raw_dir)
        if not docs:
            logger.warning("no_pdfs_found", extra={"extra_fields": {"raw_dir": str(raw_dir)}})
            return IngestStats(docs=0, chunks=0, avg_tokens=0.0, failed_chunks=0, time_taken_ms=0.0)

        all_chunks: list[ChunkData] = []
        total_failed = 0
        for doc in docs:
            try:
                pages = extract_pdf_pages(doc.path)
                chunks, failed = chunk_pages(pages, doc)
                all_chunks.extend(chunks)
                total_failed += failed
                logger.info(
                    "pdf_chunked",
                    extra={
                        "extra_fields": {
                            "file": doc.path.name,
                            "pages": len(pages),
                            "chunks": len(chunks),
                            "failed_chunks": failed,
                        }
                    },
                )
            except Exception as exc:
                total_failed += 1
                logger.error(
                    "pdf_parse_failed",
                    extra={"extra_fields": {"file": doc.path.name, "error": str(exc)}},
                )

        # Deduplicate by chunk_id to prevent ChromaDB DuplicateIDError on repeated boilerplate
        deduped: dict[str, ChunkData] = {}
        for chunk in all_chunks:
            deduped.setdefault(chunk.chunk_id, chunk)
        unique_chunks = list(deduped.values())

        gateway = LLMGateway(cfg)
        collection = get_chroma_collection(cfg)

        for start in range(0, len(unique_chunks), batch_size):
            batch = unique_chunks[start : start + batch_size]
            embeddings = gateway.embed([c.embedding_text for c in batch])
            _upsert_chroma(collection, batch, embeddings)
            _upsert_postgres(batch, cfg.postgres_url)

    total_tokens = sum(c.token_count for c in unique_chunks)
    avg_tokens = round(total_tokens / len(unique_chunks), 2) if unique_chunks else 0.0
    stats = IngestStats(
        docs=len(docs),
        chunks=len(unique_chunks),
        avg_tokens=avg_tokens,
        failed_chunks=total_failed,
        time_taken_ms=timings.get("ingest_total_ms", 0.0),
    )
    logger.info(
        "ingest_complete",
        extra={
            "extra_fields": {
                "docs": stats.docs,
                "chunks": stats.chunks,
                "avg_tokens": stats.avg_tokens,
                "failed_chunks": stats.failed_chunks,
                "time_taken_ms": stats.time_taken_ms,
            }
        },
    )
    return stats
