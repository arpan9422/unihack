from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from app.core.config import (
    DatabaseConfigurationError,
    Settings,
    get_settings,
    normalize_database_url,
    parse_database_url,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgresql://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("postgres://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("postgresql+asyncpg://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        (
            "postgresql://u:p@h:5432/db?sslmode=require",
            "postgresql+asyncpg://u:p@h:5432/db",
        ),
        (
            "postgres://u:p@h:5432/db?sslmode=verify-full&application_name=prism",
            "postgresql+asyncpg://u:p@h:5432/db",
        ),
        ("", ""),
        ("mysql://u:p@h/db", "mysql://u:p@h/db"),
    ],
)
def test_normalize_database_url(raw: str, expected: str) -> None:
    assert normalize_database_url(raw) == expected


def test_parse_database_url_preserves_supabase_host_with_special_char_password() -> None:
    # Regression test: a password containing "@" used to make SQLAlchemy's
    # make_url swallow the host into the userinfo, producing
    # "[Errno 8] nodename nor servname provided, or not known".
    url = (
        "postgresql://postgres.abcd1234:p@ss:w0rd@"
        "aws-0-us-west-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    parsed = parse_database_url(url)
    assert parsed.drivername == "postgresql+asyncpg"
    assert parsed.username == "postgres.abcd1234"
    assert parsed.password == "p@ss:w0rd"
    assert parsed.host == "aws-0-us-west-1.pooler.supabase.com"
    assert parsed.port == 5432
    assert parsed.database == "postgres"


def test_normalized_string_roundtrips_through_make_url() -> None:
    url = (
        "postgresql://postgres.abcd1234:p@ss:w0rd@"
        "aws-0-us-west-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    reparsed = make_url(normalize_database_url(url))
    assert reparsed.host == "aws-0-us-west-1.pooler.supabase.com"
    assert reparsed.port == 5432
    assert reparsed.username == "postgres.abcd1234"
    assert reparsed.password == "p@ss:w0rd"


def test_settings_loads_database_url_from_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql://u:p@h:5432/db?sslmode=require\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=str(env_file))
    assert settings.database_url == "postgresql://u:p@h:5432/db?sslmode=require"
    assert settings.sqlalchemy_database_url == "postgresql+asyncpg://u:p@h:5432/db"


def test_settings_loads_database_url_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    settings = Settings(_env_file=None)
    assert settings.database_url == "postgresql://u:p@h/db"
    assert settings.sqlalchemy_database_url == "postgresql+asyncpg://u:p@h/db"


def test_missing_database_url_raises_clear_error() -> None:
    settings = Settings(_env_file=None, database_url="")
    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL"):
        _ = settings.sqlalchemy_database_url


def test_get_settings_returns_settings() -> None:
    assert isinstance(get_settings(), Settings)