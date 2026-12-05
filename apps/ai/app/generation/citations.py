import re
from difflib import SequenceMatcher

from app.core.logging import get_logger
from app.generation.schema import Citation
from app.retrieval.vector import RetrievedChunk

logger = get_logger(__name__)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def quote_exists_in_chunk(quote: str, chunk_text: str, min_ratio: float = 0.78) -> bool:
    """Return True if quote appears in chunk_text (exact or fuzzy window match)."""
    norm_quote = _normalize(quote)
    norm_chunk = _normalize(chunk_text)
    if not norm_quote or len(norm_quote) < 5:
        return False
    if norm_quote in norm_chunk:
        return True

    q_len = len(norm_quote)
    if q_len > len(norm_chunk):
        return SequenceMatcher(None, norm_quote, norm_chunk).ratio() >= min_ratio

    step = max(10, q_len // 4)
    for start in range(0, len(norm_chunk) - q_len + 1, step):
        window = norm_chunk[start : start + q_len]
        if SequenceMatcher(None, norm_quote, window).ratio() >= min_ratio:
            return True
    return False


def verify_citations(
    citations: list[Citation],
    retrieved_chunks: list[RetrievedChunk],
) -> tuple[list[Citation], list[int]]:
    """Keep only citations whose chunk_id was retrieved and quote exists in chunk text."""
    by_id = {c.chunk_id: c for c in retrieved_chunks}
    verified: list[Citation] = []
    dropped_ids: list[int] = []

    for cit in citations:
        chunk = by_id.get(cit.chunk_id)
        if chunk is None:
            dropped_ids.append(cit.id)
            logger.warning(
                "citation_dropped_missing_chunk",
                extra={"extra_fields": {"citation_id": cit.id, "chunk_id": cit.chunk_id}},
            )
            continue
        if not quote_exists_in_chunk(cit.quote, chunk.text):
            dropped_ids.append(cit.id)
            logger.warning(
                "citation_dropped_quote_mismatch",
                extra={"extra_fields": {"citation_id": cit.id, "chunk_id": cit.chunk_id}},
            )
            continue
        verified.append(cit)

    return verified, dropped_ids
