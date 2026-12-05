from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.llm import gateway as gateway_module
from app.llm.gateway import LLMGateway
from app.main import app


def _write_models_yaml(tmp_path: Path) -> Path:
    cfg = tmp_path / "models.yaml"
    cfg.write_text(
        """
roles:
  embedding:
    timeout_s: 10
    max_retries: 0
    candidates:
      - provider: gemini
        model: gemini/gemini-embedding-001
  router_small:
    timeout_s: 10
    max_retries: 0
    candidates:
      - provider: gemini
        model: gemini/gemini-2.5-flash-lite
      - provider: kilo
        model: openai/kilo-auto/free
  generator_large:
    timeout_s: 10
    max_retries: 0
    candidates:
      - provider: gemini
        model: gemini/gemini-3-flash
""",
        encoding="utf-8",
    )
    return cfg


def test_complete_falls_back_to_next_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the primary model fails, gateway falls back to the next candidate."""
    cfg_path = _write_models_yaml(tmp_path)
    settings = Settings(
        gemini_api_key="test-gem",
        kilo_api_key="test-kilo",
        models_config_path=cfg_path,
    )
    calls: list[str] = []

    def fake_completion(**kwargs: object) -> object:
        model = str(kwargs["model"])
        calls.append(model)
        if model.startswith("gemini/"):
            raise RuntimeError("rate limited")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="PONG"))],
            usage=SimpleNamespace(prompt_tokens=5, completion_tokens=1),
        )

    monkeypatch.setattr(gateway_module.litellm, "completion", fake_completion)

    gw = LLMGateway(settings)
    res = gw.complete([{"role": "user", "content": "ping"}], model_role="router_small")
    assert res.content == "PONG"
    assert res.model == "openai/kilo-auto/free"
    assert calls == ["gemini/gemini-2.5-flash-lite", "openai/kilo-auto/free"]


def test_embed_returns_vectors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """embed() returns float vectors from LiteLLM response."""
    cfg_path = _write_models_yaml(tmp_path)
    settings = Settings(gemini_api_key="test-gem", models_config_path=cfg_path)

    def fake_embedding(**_kwargs: object) -> object:
        return SimpleNamespace(data=[{"embedding": [0.1, 0.2, 0.3]}])

    monkeypatch.setattr(gateway_module.litellm, "embedding", fake_embedding)

    gw = LLMGateway(settings)
    vecs = gw.embed(["hello gst"])
    assert vecs == [[0.1, 0.2, 0.3]]


def test_debug_llm_ping_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /debug/llm-ping returns 200 with model metadata when gateway succeeds."""
    from app.api import debug as debug_module

    class FakeGateway:
        def __init__(self, _settings: object) -> None:
            pass

        def complete(self, **_kwargs: object) -> gateway_module.CompletionResult:
            return gateway_module.CompletionResult(
                content="PONG",
                model="gemini/gemini-2.5-flash-lite",
                provider="gemini",
                tokens_in=6,
                tokens_out=1,
            )

    monkeypatch.setattr(debug_module, "LLMGateway", FakeGateway)
    client = TestClient(app)
    resp = client.get("/debug/llm-ping")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["reply"] == "PONG"
    assert body["model"] == "gemini/gemini-2.5-flash-lite"
