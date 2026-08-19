"""Unit tests for Redis configuration, client, and health check.

All tests use mocks — no live Redis required.
"""
import pytest

from app.core.config import RedisConfigurationError, Settings
from app.services import redis as redis_mod
from app.services.redis import connection as conn_mod


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def test_redis_url_loaded_from_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("REDIS_URL=redis://localhost:6380\n", encoding="utf-8")
    settings = Settings(_env_file=str(env_file))
    assert settings.redis_url == "redis://localhost:6380"
    assert settings.redis_connection_url == "redis://localhost:6380"


def test_redis_url_from_environment(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://custom-host:6380/0")
    settings = Settings(_env_file=None)
    assert settings.redis_url == "redis://custom-host:6380/0"
    assert settings.redis_connection_url == "redis://custom-host:6380/0"


def test_redis_url_stripped():
    settings = Settings(_env_file=None, redis_url="  redis://localhost:6380  ")
    assert settings.redis_connection_url == "redis://localhost:6380"


def test_missing_redis_url_raises_error():
    settings = Settings(_env_file=None, redis_url="")
    with pytest.raises(RedisConfigurationError, match="REDIS_URL"):
        settings.redis_connection_url


# ---------------------------------------------------------------------------
# Client initialization
# ---------------------------------------------------------------------------

def _reset_redis():
    conn_mod._client = None


def test_get_redis_client_creates_singleton(monkeypatch):
    _reset_redis()
    try:
        settings = Settings(_env_file=None, redis_url="redis://localhost:6380")
        monkeypatch.setattr(conn_mod, "get_settings", lambda: settings)

        fake_client = object()
        monkeypatch.setattr("redis.asyncio.from_url", lambda *a, **kw: fake_client)

        assert conn_mod.get_redis_client() is fake_client
        assert conn_mod.get_redis_client() is fake_client
    finally:
        _reset_redis()


def test_get_redis_client_passes_correct_url(monkeypatch):
    _reset_redis()
    try:
        settings = Settings(_env_file=None, redis_url="redis://myhost:6380/1")
        monkeypatch.setattr(conn_mod, "get_settings", lambda: settings)

        captured = {}

        def fake_from_url(url, **kwargs):
            captured["url"] = url
            captured["kwargs"] = kwargs
            return object()

        monkeypatch.setattr("redis.asyncio.from_url", fake_from_url)
        conn_mod.get_redis_client()

        assert captured["url"] == "redis://myhost:6380/1"
        assert captured["kwargs"]["decode_responses"] is True
        assert captured["kwargs"]["socket_connect_timeout"] == 5
    finally:
        _reset_redis()


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_check_redis_ping_succeeds(monkeypatch):
    _reset_redis()
    try:
        settings = Settings(_env_file=None, redis_url="redis://localhost:6380")
        monkeypatch.setattr(conn_mod, "get_settings", lambda: settings)

        class FakeRedis:
            async def ping(self):
                return True

        monkeypatch.setattr("redis.asyncio.from_url", lambda *a, **kw: FakeRedis())

        result = await conn_mod.check_redis_connection()
        assert result.ok is True
        assert result.detail == "PING succeeded"
    finally:
        _reset_redis()


@pytest.mark.asyncio
async def test_check_redis_ping_connection_refused(monkeypatch):
    _reset_redis()
    try:
        settings = Settings(_env_file=None, redis_url="redis://localhost:6380")
        monkeypatch.setattr(conn_mod, "get_settings", lambda: settings)

        class FailingRedis:
            async def ping(self):
                raise ConnectionRefusedError("Connection refused")

        monkeypatch.setattr("redis.asyncio.from_url", lambda *a, **kw: FailingRedis())

        result = await conn_mod.check_redis_connection()
        assert result.ok is False
        assert "PING failed" in result.detail
    finally:
        _reset_redis()


@pytest.mark.asyncio
async def test_check_redis_missing_url(monkeypatch):
    _reset_redis()
    try:
        settings = Settings(_env_file=None, redis_url="")
        monkeypatch.setattr(conn_mod, "get_settings", lambda: settings)

        result = await conn_mod.check_redis_connection()
        assert result.ok is False
        assert "REDIS_URL" in result.detail
    finally:
        _reset_redis()


# ---------------------------------------------------------------------------
# Shutdown
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_close_redis_client_is_idempotent(monkeypatch):
    _reset_redis()
    try:
        settings = Settings(_env_file=None, redis_url="redis://localhost:6380")
        monkeypatch.setattr(conn_mod, "get_settings", lambda: settings)

        closed = []

        class FakeRedis:
            async def aclose(self):
                closed.append(True)

        monkeypatch.setattr("redis.asyncio.from_url", lambda *a, **kw: FakeRedis())
        conn_mod.get_redis_client()

        await conn_mod.close_redis_client()
        assert len(closed) == 1
        assert conn_mod._client is None

        await conn_mod.close_redis_client()
        assert len(closed) == 1
    finally:
        _reset_redis()
