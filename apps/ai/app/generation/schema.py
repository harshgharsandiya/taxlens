from typing import Literal

from pydantic import BaseModel, Field

from app.retrieval.filters import SearchFilters


class Citation(BaseModel):
    """Single source citation attached to an answer."""

    id: int
    chunk_id: str
    source: str
    section: str | None = None
    quote: str
    url: str | None = None


class AnswerOut(BaseModel):
    """Structured LLM answer schema (answer first for streaming compatibility)."""

    answer: str
    confidence: Literal["high", "medium", "low"]
    citations: list[Citation] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    requires_professional_review: bool = False
    out_of_scope: bool = False


class ChatMetrics(BaseModel):
    """Per-stage latency and token usage metrics."""

    embed_ms: float
    retrieve_ms: float
    generate_ms: float
    total_ms: float
    tokens_in: int
    tokens_out: int


class ChatRequest(BaseModel):
    """Request body for POST /chat."""

    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    filters: SearchFilters | None = None


class ChatResponse(AnswerOut):
    """Response body for POST /chat extending AnswerOut with stage metrics."""

    metrics: ChatMetrics
