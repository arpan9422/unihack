import pytest

from app.core.config import DatabaseConfigurationError, Settings
from app.db import database


def test_get_engine_raises_without_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(_env_file=None, database_url=""),
    )
    database._engine = None
    try:
        with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL"):
            database.get_engine()
    finally:
        database._engine = None


def test_get_engine_configures_asyncpg_and_ssl_require(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql://u:p@h:5432/db?sslmode=require",
    )
    captured: dict = {}

    def fake_create_async_engine(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return object()

    monkeypatch.setattr(database, "get_settings", lambda: settings)
    monkeypatch.setattr(database, "create_async_engine", fake_create_async_engine)
    database._engine = None
    try:
        database.get_engine()
    finally:
        database._engine = None

    url = captured["url"]
    kwargs = captured["kwargs"]
    assert url.drivername == "postgresql+asyncpg"
    assert url.username == "u"
    assert url.password == "p"
    assert url.host == "h"
    assert url.port == 5432
    assert url.database == "db"
    assert kwargs["connect_args"] == {"ssl": "require"}
    assert kwargs["pool_pre_ping"] is True
    assert kwargs["pool_size"] == 10
    assert kwargs["max_overflow"] == 10