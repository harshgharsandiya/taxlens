from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import litellm
import yaml
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Silence verbose LiteLLM startup logs
litellm.suppress_debug_info = True


class ModelCandidate(BaseModel):
    """Single model entry in config/models.yaml."""

    provider: str
    model: str
    dimensions: int | None = None


class RoleConfig(BaseModel):
    """Configuration for a model role (embedding, router_small, generator_large)."""

    timeout_s: int = 30
    max_retries: int = 2
    candidates: list[ModelCandidate] = Field(default_factory=list)


class ModelsConfig(BaseModel):
    """Root schema for config/models.yaml."""

    roles: dict[str, RoleConfig]


@dataclass
class CompletionResult:
    """Normalized result from an LLM completion call."""

    content: str
    model: str
    provider: str
    tokens_in: int = 0
    tokens_out: int = 0


@lru_cache(maxsize=4)
def load_models_config(path: Path) -> ModelsConfig:
    """Load and validate model configuration from YAML."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return ModelsConfig.model_validate(raw)


@lru_cache(maxsize=2)
def _get_local_embedder(model_name: str) -> Any:
    """Lazy-load a local SentenceTransformer model for fallback embeddings."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name)


def _provider_credentials(candidate: ModelCandidate, settings: Settings) -> dict[str, Any] | None:
    """Return LiteLLM credential kwargs for a provider, or None if key is missing."""
    provider = candidate.provider.lower()
    if provider == "gemini":
        if not settings.gemini_api_key:
            return None
        return {"api_key": settings.gemini_api_key}
    if provider == "nvidia_nim":
        if not settings.nvidia_api_key:
            return None
        return {"api_key": settings.nvidia_api_key}
    if provider == "kilo":
        if not settings.kilo_api_key:
            return None
        return {"api_key": settings.kilo_api_key, "api_base": settings.kilo_base_url}
    if provider == "local":
        return {}
    return {}


class LLMGateway:
    """Unified LiteLLM gateway with retries, timeouts, and provider fallback."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.config = load_models_config(self.settings.models_config_path)

    def _role(self, model_role: str) -> RoleConfig:
        if model_role not in self.config.roles:
            raise ValueError(f"Unknown model role: {model_role}")
        return self.config.roles[model_role]

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of texts using the configured embedding role with fallback."""
        if not texts:
            return []

        role_cfg = self._role("embedding")
        errors: list[str] = []

        for candidate in role_cfg.candidates:
            creds = _provider_credentials(candidate, self.settings)
            if creds is None:
                errors.append(f"{candidate.model}: missing API key")
                continue

            if candidate.provider.lower() == "local":
                try:
                    model = _get_local_embedder(candidate.model)
                    vectors = model.encode(texts, normalize_embeddings=True)
                    return [list(map(float, row)) for row in vectors]
                except Exception as exc:
                    errors.append(f"{candidate.model}: {exc}")
                    logger.warning(
                        "local_embedding_failed",
                        extra={"extra_fields": {"model": candidate.model, "error": str(exc)}},
                    )
                continue

            for attempt in range(role_cfg.max_retries + 1):
                try:
                    kwargs: dict[str, Any] = {
                        "model": candidate.model,
                        "input": texts,
                        "timeout": role_cfg.timeout_s,
                        **creds,
                    }
                    if candidate.dimensions is not None:
                        kwargs["dimensions"] = candidate.dimensions
                    resp = litellm.embedding(**kwargs)
                    data = resp.data if hasattr(resp, "data") else resp["data"]
                    return [list(map(float, item["embedding"])) for item in data]
                except Exception as exc:
                    errors.append(f"{candidate.model} (attempt {attempt + 1}): {exc}")
                    logger.warning(
                        "embedding_attempt_failed",
                        extra={
                            "extra_fields": {
                                "model": candidate.model,
                                "attempt": attempt + 1,
                                "error": str(exc),
                            }
                        },
                    )

        raise RuntimeError(f"All embedding candidates failed: {'; '.join(errors)}")

    def complete(
        self,
        messages: list[dict[str, str]],
        model_role: str = "generator_large",
        **kw: Any,
    ) -> CompletionResult:
        """Run a chat completion for a model role with retries and fallback."""
        role_cfg = self._role(model_role)
        errors: list[str] = []

        for candidate in role_cfg.candidates:
            creds = _provider_credentials(candidate, self.settings)
            if creds is None:
                errors.append(f"{candidate.model}: missing API key")
                continue

            for attempt in range(role_cfg.max_retries + 1):
                try:
                    call_kwargs: dict[str, Any] = {
                        "model": candidate.model,
                        "messages": messages,
                        "timeout": role_cfg.timeout_s,
                        **creds,
                        **kw,
                    }
                    resp = litellm.completion(**call_kwargs)
                    choice = resp.choices[0]
                    content = choice.message.content or ""
                    usage = getattr(resp, "usage", None)
                    tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
                    tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
                    return CompletionResult(
                        content=content,
                        model=candidate.model,
                        provider=candidate.provider,
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                    )
                except Exception as exc:
                    errors.append(f"{candidate.model} (attempt {attempt + 1}): {exc}")
                    logger.warning(
                        "completion_attempt_failed",
                        extra={
                            "extra_fields": {
                                "role": model_role,
                                "model": candidate.model,
                                "attempt": attempt + 1,
                                "error": str(exc),
                            }
                        },
                    )

        raise RuntimeError(
            f"All completion candidates failed for role '{model_role}': {'; '.join(errors)}"
        )
