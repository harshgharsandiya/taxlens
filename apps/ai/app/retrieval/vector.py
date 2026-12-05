from dataclasses import dataclass

from app.core.config import Settings, get_settings
from app.core.timing import timed_stage
from app.ingestion.pipeline import get_chroma_collection
from app.llm.gateway import LLMGateway
from app.retrieval.filters import SearchFilters, build_chroma_where


@dataclass(frozen=True)
class RetrievedChunk:
    """A retrieved GST chunk with its similarity score and metadata."""

    chunk_id: str
    text: str
    score: float
    source_file: str
    act: str
    doc_type: str
    section: str | None = None
    rule: str | None = None
    contextual_header: str = ""
    source_url: str | None = None


def search(
    query: str,
    top_k: int = 5,
    filters: SearchFilters | None = None,
    settings: Settings | None = None,
) -> tuple[list[RetrievedChunk], dict[str, float]]:
    """Run plain vector search against ChromaDB and return chunks + stage timings."""
    cfg = settings or get_settings()
    timings: dict[str, float] = {}

    gateway = LLMGateway(cfg)
    with timed_stage("embed_ms", timings):
        query_vec = gateway.embed([query])[0]

    collection = get_chroma_collection(cfg)
    where = build_chroma_where(filters)

    with timed_stage("retrieve_ms", timings):
        raw = collection.query(
            query_embeddings=[query_vec],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

    ids = (raw.get("ids") or [[]])[0]
    docs = (raw.get("documents") or [[]])[0]
    metas = (raw.get("metadatas") or [[]])[0]
    dists = (raw.get("distances") or [[]])[0]

    results: list[RetrievedChunk] = []
    for cid, doc_text, meta, dist in zip(ids, docs, metas, dists, strict=False):
        meta_dict = meta or {}
        score = round(max(0.0, 1.0 - float(dist)), 4)
        results.append(
            RetrievedChunk(
                chunk_id=str(cid),
                text=str(doc_text),
                score=score,
                source_file=str(meta_dict.get("source_file", "")),
                act=str(meta_dict.get("act", "GST")),
                doc_type=str(meta_dict.get("doc_type", "act")),
                section=str(meta_dict["section"]) if meta_dict.get("section") else None,
                rule=str(meta_dict["rule"]) if meta_dict.get("rule") else None,
                contextual_header=str(meta_dict.get("contextual_header", "")),
                source_url=str(meta_dict["source_url"]) if meta_dict.get("source_url") else None,
            )
        )

    return results, timings
