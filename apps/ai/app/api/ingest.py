from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from app.ingestion.pipeline import IngestStats, ingest_directory

router = APIRouter(tags=["ingest"])


class IngestRequest(BaseModel):
    """Request body for POST /ingest."""

    raw_dir: str = "data/raw"
    batch_size: int = 16


class IngestResponse(BaseModel):
    """Response payload for POST /ingest."""

    docs: int
    chunks: int
    avg_tokens: float
    failed_chunks: int
    time_taken_ms: float


@router.post("/ingest", response_model=IngestResponse)
def run_ingest(req: IngestRequest) -> IngestResponse:
    """Trigger idempotent PDF ingestion into ChromaDB and Postgres."""
    stats: IngestStats = ingest_directory(
        raw_dir=Path(req.raw_dir),
        batch_size=req.batch_size,
    )
    return IngestResponse(
        docs=stats.docs,
        chunks=stats.chunks,
        avg_tokens=stats.avg_tokens,
        failed_chunks=stats.failed_chunks,
        time_taken_ms=stats.time_taken_ms,
    )
