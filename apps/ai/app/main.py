from fastapi import FastAPI

from app.api.chat import router as chat_router
from app.api.debug import router as debug_router
from app.api.health import router as health_router
from app.api.ingest import router as ingest_router
from app.core.config import get_settings
from app.core.logging import setup_logging

settings = get_settings()
setup_logging(settings.log_level)

app = FastAPI(
    title="TaxLens AI Service",
    version="0.1.0",
    description="GST Compliance Copilot RAG API",
)

app.include_router(health_router)
app.include_router(debug_router)
app.include_router(ingest_router)
app.include_router(chat_router)
