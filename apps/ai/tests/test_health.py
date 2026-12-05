from fastapi.testclient import TestClient

from app.api import health as health_module
from app.api.health import DependencyStatus
from app.main import app


def test_health_all_ok(monkeypatch: object) -> None:
    """Return 200 and status='ok' when all dependencies are healthy."""
    import pytest

    assert isinstance(monkeypatch, pytest.MonkeyPatch)
    monkeypatch.setattr(health_module, "check_postgres", lambda _: DependencyStatus(status="ok"))
    monkeypatch.setattr(health_module, "check_redis", lambda _: DependencyStatus(status="ok"))
    monkeypatch.setattr(health_module, "check_chroma", lambda _h, _p: DependencyStatus(status="ok"))

    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["postgres"]["status"] == "ok"
    assert body["redis"]["status"] == "ok"
    assert body["chroma"]["status"] == "ok"


def test_health_degraded_when_dependency_fails(monkeypatch: object) -> None:
    """Return 503 and status='degraded' when any dependency is unreachable."""
    import pytest

    assert isinstance(monkeypatch, pytest.MonkeyPatch)
    monkeypatch.setattr(health_module, "check_postgres", lambda _: DependencyStatus(status="ok"))
    monkeypatch.setattr(
        health_module,
        "check_redis",
        lambda _: DependencyStatus(status="error", detail="connection refused"),
    )
    monkeypatch.setattr(health_module, "check_chroma", lambda _h, _p: DependencyStatus(status="ok"))

    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["redis"]["status"] == "error"
