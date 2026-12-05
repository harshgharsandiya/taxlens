from typing import Literal

import httpx
import redis
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.core.logging import get_logger

router = APIRouter(tags=["health"])
logger = get_logger(__name__)


class DependencyStatus(BaseModel):
    """Connectivity status for an external dependency."""

    status: Literal["ok", "error"]
    detail: str | None = None


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: Literal["ok", "degraded"]
    postgres: DependencyStatus
    redis: DependencyStatus
    chroma: DependencyStatus


def check_postgres(postgres_url: str) -> DependencyStatus:
    """Verify Postgres connectivity with SELECT 1."""
    try:
        engine = create_engine(
            postgres_url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 3},
        )
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return DependencyStatus(status="ok")
    except Exception as exc:
        logger.warning("postgres_health_check_failed", extra={"extra_fields": {"error": str(exc)}})
        return DependencyStatus(status="error", detail=str(exc))


def check_redis(redis_url: str) -> DependencyStatus:
    """Verify Redis connectivity with PING."""
    try:
        client = redis.from_url(redis_url, socket_connect_timeout=3, socket_timeout=3)
        client.ping()
        client.close()
        return DependencyStatus(status="ok")
    except Exception as exc:
        logger.warning("redis_health_check_failed", extra={"extra_fields": {"error": str(exc)}})
        return DependencyStatus(status="error", detail=str(exc))


def check_chroma(host: str, port: int) -> DependencyStatus:
    """Verify ChromaDB connectivity via its heartbeat endpoint."""
    try:
        url = f"http://{host}:{port}/api/v1/heartbeat"
        resp = httpx.get(url, timeout=3.0)
        resp.raise_for_status()
        return DependencyStatus(status="ok")
    except Exception as exc:
        logger.warning("chroma_health_check_failed", extra={"extra_fields": {"error": str(exc)}})
        return DependencyStatus(status="error", detail=str(exc))


@router.get("/health", response_model=HealthResponse)
def health() -> JSONResponse:
    """Check connectivity to Postgres, Redis, and ChromaDB."""
    settings = get_settings()
    pg = check_postgres(settings.postgres_url)
    rd = check_redis(settings.redis_url)
    ch = check_chroma(settings.chroma_host, settings.chroma_port)

    all_ok = pg.status == "ok" and rd.status == "ok" and ch.status == "ok"
    payload = HealthResponse(
        status="ok" if all_ok else "degraded",
        postgres=pg,
        redis=rd,
        chroma=ch,
    )
    http_status = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=http_status, content=payload.model_dump())
