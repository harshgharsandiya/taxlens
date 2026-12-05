from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.timing import timed_stage
from app.llm.gateway import LLMGateway

router = APIRouter(prefix="/debug", tags=["debug"])


class LLMPingResponse(BaseModel):
    """Response for the dev-only /debug/llm-ping endpoint."""

    ok: bool
    model: str
    provider: str
    reply: str
    latency_ms: float
    tokens_in: int
    tokens_out: int


@router.get("/llm-ping", response_model=LLMPingResponse)
def llm_ping(role: str = "router_small") -> LLMPingResponse:
    """Send a minimal prompt through LLMGateway to verify provider connectivity."""
    settings = get_settings()
    if not settings.is_dev:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Debug endpoint disabled outside development",
        )

    gateway = LLMGateway(settings)
    timing: dict[str, float] = {}
    with timed_stage("llm_ping_ms", timing):
        result = gateway.complete(
            messages=[{"role": "user", "content": "Reply with exactly: PONG"}],
            model_role=role,
            temperature=0.0,
            max_tokens=16,
        )

    return LLMPingResponse(
        ok=True,
        model=result.model,
        provider=result.provider,
        reply=result.content.strip(),
        latency_ms=timing["llm_ping_ms"],
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
    )
