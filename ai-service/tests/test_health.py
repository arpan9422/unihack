import pytest
from fastapi.testclient import TestClient

from app.db.connect import DatabaseCheckResult
from app.main import app
from app.services.redis.connection import RedisCheckResult


async def _db_ok() -> DatabaseCheckResult:
    return DatabaseCheckResult(ok=True, detail="SELECT 1 succeeded")


async def _db_fail() -> DatabaseCheckResult:
    return DatabaseCheckResult(ok=False, detail="SELECT 1 failed: connection refused")


async def _redis_ok() -> RedisCheckResult:
    return RedisCheckResult(ok=True, detail="PING succeeded")


async def _redis_fail() -> RedisCheckResult:
    return RedisCheckResult(ok=False, detail="PING failed: Connection refused")


def test_health_liveness() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_ready_all_healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.routes.health.check_database_connection", _db_ok)
    monkeypatch.setattr("app.routes.health.check_redis_connection", _redis_ok)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["database"] == {"ok": True, "detail": "SELECT 1 succeeded"}
    assert body["redis"] == {"ok": True, "detail": "PING succeeded"}


def test_health_ready_db_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.routes.health.check_database_connection", _db_fail)
    monkeypatch.setattr("app.routes.health.check_redis_connection", _redis_ok)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["database"]["ok"] is False
    assert body["redis"]["ok"] is True


def test_health_ready_redis_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.routes.health.check_database_connection", _db_ok)
    monkeypatch.setattr("app.routes.health.check_redis_connection", _redis_fail)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["database"]["ok"] is True
    assert body["redis"]["ok"] is False


def test_health_ready_both_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.routes.health.check_database_connection", _db_fail)
    monkeypatch.setattr("app.routes.health.check_redis_connection", _redis_fail)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["database"]["ok"] is False
    assert body["redis"]["ok"] is False
