"""Environment configuration for the PRISM AI service.

Settings are loaded from environment variables and an optional ``.env``
file. Secrets must never be hard-coded here; ``DATABASE_URL`` is read
from the environment (see ``ai-service/.env.example``).
"""
from functools import lru_cache
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# Directory of the ai-service package (parent of app/core/).
SERVICE_ROOT = Path(__file__).resolve().parents[2]

_POSTGRES_SCHEMES = ("postgresql://", "postgres://", "postgresql+asyncpg://")


class DatabaseConfigurationError(RuntimeError):
    """Raised when the database configuration is missing or invalid."""


class RedisConfigurationError(RuntimeError):
    """Raised when the Redis configuration is missing or invalid."""


class LLMConfigurationError(RuntimeError):
    """Raised when the LLM configuration is missing or invalid."""


class LangfuseConfigurationError(RuntimeError):
    """Raised when Langfuse configuration is invalid (enabled but missing keys)."""


class WebAcquisitionConfigurationError(RuntimeError):
    """Raised when web acquisition (SearXNG/Crawl4AI) configuration is invalid."""


def parse_database_url(url: str) -> URL:
    """Parse a ``postgres://`` / ``postgresql://`` URL into a SQLAlchemy URL.

    The netloc is split on the *last* ``@`` (RFC 3986 convention) so that
    unencoded special characters in the password (for example the ``@``
    produced by Supabase password generators) are preserved and forwarded
    to asyncpg verbatim - matching the behaviour of the direct
    ``asyncpg.connect(host=..., password=...)`` call. This avoids the
    fragile regex-based URL parsing used by ``make_url``, which would
    swallow the host into the userinfo when a password contains ``@``.

    The returned URL always uses the ``postgresql+asyncpg`` driver and
    carries no query parameters; SSL is configured separately on the
    engine.
    """
    parts = urlsplit(url)
    userinfo, sep, hostport = parts.netloc.rpartition("@")
    username: Optional[str] = None
    password: Optional[str] = None
    if sep:
        if ":" in userinfo:
            username, password = userinfo.split(":", 1)
        else:
            username = userinfo

    host: Optional[str] = None
    port: Optional[int] = None
    if ":" in hostport:
        candidate_host, candidate_port = hostport.rsplit(":", 1)
        if candidate_port.isdigit():
            host, port = candidate_host, int(candidate_port)
        else:
            host = hostport
    else:
        host = hostport

    database = parts.path.lstrip("/") or None

    return URL.create(
        drivername="postgresql+asyncpg",
        username=username,
        password=password,
        host=host,
        port=port,
        database=database,
    )


def normalize_database_url(url: str) -> str:
    """Normalize a database URL to the ``postgresql+asyncpg://`` scheme.

    Only ``postgresql://`` and ``postgres://`` URLs are rewritten; other
    schemes are returned unchanged. Query parameters (such as Supabase's
    ``sslmode``) are intentionally dropped - SSL is configured explicitly
    on the engine via ``connect_args``.
    """
    if not url:
        return ""
    url = url.strip()
    if not url.startswith(_POSTGRES_SCHEMES):
        return url
    return parse_database_url(url).render_as_string(hide_password=False)


class Settings(BaseSettings):
    """Typed access to the AI service environment configuration."""

    model_config = SettingsConfigDict(
        env_file=SERVICE_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str = ""

    # Dedicated Redis (used for LangGraph checkpoints, execution state, caching).
    # Not the persistent database — Supabase PostgreSQL remains authoritative.
    redis_url: str = ""

    # LLM provider configuration.
    llm_provider: str = "ollama"
    ollama_api_key: str = ""
    ollama_base_url: str = "https://ollama.com"
    ollama_model: str = "kimi-k2.6"
    llm_timeout: int = 60

    # Langfuse observability.
    langfuse_enabled: bool = False
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_tracing_environment: str = "development"

    # Web acquisition — search provider + Crawl4AI (scrape/crawl).
    # Jina Search is the primary provider; SearXNG remains available as an
    # optional/local provider. Provider selection is driven by SEARCH_PROVIDER.
    search_provider: str = "jina"
    jina_api_key: str = ""
    jina_search_url: str = "https://s.jina.ai"
    jina_timeout: int = 30
    # SearXNG is a self-hosted instance; no API key or credits required.
    searxng_url: str = ""
    searxng_timeout: int = 30
    # Crawl4AI is a separate Docker service owning the browser runtime.
    crawl4ai_url: str = ""
    crawl4ai_timeout: int = 60

    # Storage configuration (S3 / MinIO / In-Memory).
    storage_backend: str = "in_memory"
    s3_endpoint: str = ""
    s3_bucket: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    # Connection pool tuning for the async SQLAlchemy engine.
    db_echo: bool = False
    db_pool_pre_ping: bool = True
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800

    @property
    def sqlalchemy_database_url(self) -> str:
        """The ``DATABASE_URL`` normalized for SQLAlchemy async (asyncpg)."""
        url = normalize_database_url(self.database_url)
        if not url:
            raise DatabaseConfigurationError(
                "DATABASE_URL is not configured. Copy ai-service/.env.example "
                "to ai-service/.env and set DATABASE_URL."
            )
        return url

    @property
    def redis_connection_url(self) -> str:
        """The ``REDIS_URL`` validated for redis.asyncio.

        Raises ``RedisConfigurationError`` when empty.
        """
        url = self.redis_url.strip() if self.redis_url else ""
        if not url:
            raise RedisConfigurationError(
                "REDIS_URL is not configured. Copy ai-service/.env.example "
                "to ai-service/.env and set REDIS_URL."
            )
        return url

    @property
    def ollama_config(self) -> dict:
        """Return Ollama provider configuration as a dict.

        Raises ``LLMConfigurationError`` when the API key is missing.
        """
        api_key = self.ollama_api_key.strip() if self.ollama_api_key else ""
        if not api_key:
            raise LLMConfigurationError(
                "OLLAMA_API_KEY is not configured. Copy ai-service/.env.example "
                "to ai-service/.env and set OLLAMA_API_KEY."
            )
        base_url = self.ollama_base_url.strip() if self.ollama_base_url else "https://ollama.com"
        model = self.ollama_model.strip() if self.ollama_model else "kimi-k2.6"
        return {
            "api_key": api_key,
            "base_url": base_url,
            "model": model,
            "timeout": self.llm_timeout,
        }

    @property
    def langfuse_config(self) -> dict:
        """Return Langfuse configuration as a dict.

        Raises ``LangfuseConfigurationError`` when enabled but keys are
        missing.
        """
        if not self.langfuse_enabled:
            return {"enabled": False}
        public_key = self.langfuse_public_key.strip() if self.langfuse_public_key else ""
        secret_key = self.langfuse_secret_key.strip() if self.langfuse_secret_key else ""
        if not public_key or not secret_key:
            raise LangfuseConfigurationError(
                "Langfuse is enabled but LANGFUSE_PUBLIC_KEY or "
                "LANGFUSE_SECRET_KEY is missing. Set LANGFUSE_ENABLED=false "
                "or provide valid keys."
            )
        return {
            "enabled": True,
            "public_key": public_key,
            "secret_key": secret_key,
            "base_url": self.langfuse_base_url.strip() or "https://cloud.langfuse.com",
            "environment": self.langfuse_tracing_environment.strip() or "development",
        }

    @property
    def web_acquisition_config(self) -> dict:
        """Return web acquisition (search provider + Crawl4AI) configuration.

        Validates ONLY the active search provider's required configuration:

        - ``jina`` (default/primary) requires ``JINA_API_KEY``.
        - ``searxng`` (optional/local) requires ``SEARXNG_URL``.

        Crawl4AI URL is always required for scraping/crawling.

        Infrastructure failures must remain visible — an unconfigured
        boundary is an error, not silently-disabled behavior.
        """
        provider = (self.search_provider.strip().lower() or "jina") if self.search_provider else "jina"
        if provider not in ("jina", "searxng"):
            raise WebAcquisitionConfigurationError(
                f"SEARCH_PROVIDER must be 'jina' or 'searxng', got '{provider}'."
            )

        searxng_url = self.searxng_url.strip() if self.searxng_url else ""
        if provider == "jina":
            jina_api_key = self.jina_api_key.strip() if self.jina_api_key else ""
            if not jina_api_key:
                raise WebAcquisitionConfigurationError(
                    "JINA_API_KEY is not configured. Set JINA_API_KEY to your "
                    "Jina Search API key (https://jina.ai)."
                )
        elif not searxng_url:
                raise WebAcquisitionConfigurationError(
                    "SEARXNG_URL is not configured. Set SEARXNG_URL to the "
                    "SearXNG instance base URL (e.g. http://localhost:8888)."
                )

        crawl4ai_url = self.crawl4ai_url.strip() if self.crawl4ai_url else ""
        if not crawl4ai_url:
            raise WebAcquisitionConfigurationError(
                "CRAWL4AI_URL is not configured. Set CRAWL4AI_URL to the "
                "Crawl4AI server base URL (e.g. http://localhost:11235)."
            )
        return {
            "search_provider": provider,
            "jina_api_key": self.jina_api_key.strip() if self.jina_api_key else "",
            "jina_search_url": self.jina_search_url.strip() or "https://s.jina.ai",
            "jina_timeout": self.jina_timeout,
            "searxng_url": searxng_url,
            "searxng_timeout": self.searxng_timeout,
            "crawl4ai_url": crawl4ai_url,
            "crawl4ai_timeout": self.crawl4ai_timeout,
        }


@lru_cache
def get_settings() -> Settings:
    """Return the application settings singleton."""
    return Settings()