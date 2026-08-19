import pytest

from app.core.config import DatabaseConfigurationError
from app.db import connect
from app.db.connect import DatabaseCheckResult


class _FakeConnection:
    def __init__(self, fail: bool) -> None:
        self._fail = fail

    async def __aenter__(self) -> "_FakeConnection":
        if self._fail:
            raise RuntimeError("connection refused")
        return self

    async def __aexit__(self, *exc: object) -> bool:
        return False

    async def execute(self, *args: object, **kwargs: object) -> None:
        return None


class _FakeEngine:
    def __init__(self, fail: bool = False) -> None:
        self._fail = fail

    def connect(self) -> _FakeConnection:
        return _FakeConnection(self._fail)


@pytest.mark.asyncio
async def test_check_database_connection_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(connect, "get_engine", lambda: _FakeEngine(fail=False))
    result = await connect.check_database_connection()
    assert isinstance(result, DatabaseCheckResult)
    assert result.ok is True
    assert result.detail == "SELECT 1 succeeded"


@pytest.mark.asyncio
async def test_check_database_connection_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(connect, "get_engine", lambda: _FakeEngine(fail=True))
    result = await connect.check_database_connection()
    assert result.ok is False
    assert "SELECT 1 failed" in result.detail


@pytest.mark.asyncio
async def test_check_database_connection_missing_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_missing_config() -> None:
        raise DatabaseConfigurationError(
            "DATABASE_URL is not configured. Copy ai-service/.env.example "
            "to ai-service/.env and set DATABASE_URL."
        )

    monkeypatch.setattr(connect, "get_engine", raise_missing_config)
    result = await connect.check_database_connection()
    assert result.ok is False
    assert "DATABASE_URL" in result.detail