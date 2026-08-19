"""Unit tests for the web acquisition boundary.

Tests cover:
- Configuration (SearXNG/Crawl4AI URLs, missing configuration)
- SearXNG client (success, empty, malformed, HTTP/timeout/network errors)
- Crawl4AI client (scrape, dynamic pages, link discovery, crawl, errors)
- TrailSearch orchestration (dedup, limits, provenance, cache, failure)
- WebAcquisitionService (search/scrape/crawl dispatch, Langfuse, errors)

All tests use mocked HTTP clients — no live SearXNG/Crawl4AI calls.
"""
import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.core.config import Settings, WebAcquisitionConfigurationError

_WEB_ACQUISITION_ENV_VARS = (
    "SEARCH_PROVIDER",
    "JINA_API_KEY",
    "JINA_SEARCH_URL",
    "JINA_TIMEOUT",
    "SEARXNG_URL",
    "SEARXNG_TIMEOUT",
    "CRAWL4AI_URL",
    "CRAWL4AI_TIMEOUT",
)


@pytest.fixture(autouse=True)
def _isolate_web_acquisition_env(monkeypatch):
    """Isolate web-acquisition configuration from the real environment.

    Tests in this module exercise missing-configuration behavior (e.g.
    ``Settings(_env_file=None)`` still reads ``os.environ``). Earlier test
    modules may import ``app.main``, whose ``load_dotenv()`` copies the
    developer's real ``.env`` into ``os.environ``, making those tests
    order-dependent. Clearing the web-acquisition variables keeps these
    tests deterministic regardless of the developer's real ``.env``.
    """
    for var in _WEB_ACQUISITION_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
from app.services.trailsearch.trailsearch import TrailSearch, get_trail_search, shutdown_trail_search
from app.services.web_acquisition.crawl4ai_client import (
    Crawl4AIClient,
    get_crawl4ai_client,
    shutdown_crawl4ai_client,
)
from app.services.web_acquisition.errors import (
    WebAcquisitionAPIError,
    WebAcquisitionAuthError,
    WebAcquisitionConfigurationError as WACfgError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)
from app.services.web_acquisition.jina_client import (
    JinaClient,
    get_jina_client,
    shutdown_jina_client,
)
from app.services.web_acquisition.models import (
    CrawlResult,
    DiscoveredLink,
    ScrapeMetadata,
    ScrapeResult,
    SearchData,
    SearchResult,
)
from app.services.web_acquisition.search_providers import (
    JinaSearchProvider,
    SearchProvider,
    SearXNGSearchProvider,
    get_search_provider,
    shutdown_search_providers,
)
from app.services.web_acquisition.searxng_client import (
    SearXNGClient,
    get_searxng_client,
    shutdown_searxng_client,
)
from app.services.web_acquisition.service import (
    WebAcquisitionClient,
    get_web_acquisition_service,
    shutdown_web_acquisition,
)


def _settings_with_urls():
    return Settings(
        _env_file=None,
        search_provider="jina",
        jina_api_key="test-jina-key",
        jina_search_url="https://s.jina.ai",
        jina_timeout=30,
        searxng_url="http://localhost:8888",
        searxng_timeout=30,
        crawl4ai_url="http://localhost:11235",
        crawl4ai_timeout=60,
    )


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def test_web_acquisition_defaults():
    settings = Settings(_env_file=None)
    assert settings.search_provider == "jina"
    assert settings.jina_api_key == ""
    assert settings.jina_search_url == "https://s.jina.ai"
    assert settings.jina_timeout == 30
    assert settings.searxng_url == ""
    assert settings.searxng_timeout == 30
    assert settings.crawl4ai_url == ""
    assert settings.crawl4ai_timeout == 60


def test_web_acquisition_config_missing_jina_key_when_active():
    settings = Settings(_env_file=None)
    with pytest.raises(WebAcquisitionConfigurationError, match="JINA_API_KEY"):
        settings.web_acquisition_config


def test_web_acquisition_config_searxng_active_requires_url():
    settings = Settings(_env_file=None, search_provider="searxng")
    with pytest.raises(WebAcquisitionConfigurationError, match="SEARXNG_URL"):
        settings.web_acquisition_config


def test_web_acquisition_config_unknown_provider():
    settings = Settings(_env_file=None, search_provider="nope")
    with pytest.raises(WebAcquisitionConfigurationError, match="SEARCH_PROVIDER"):
        settings.web_acquisition_config


def test_web_acquisition_config_valid_jina_active():
    settings = _settings_with_urls()
    config = settings.web_acquisition_config
    assert config["search_provider"] == "jina"
    assert config["jina_api_key"] == "test-jina-key"
    assert config["jina_search_url"] == "https://s.jina.ai"
    assert config["jina_timeout"] == 30
    assert config["searxng_url"] == "http://localhost:8888"
    assert config["searxng_timeout"] == 30
    assert config["crawl4ai_url"] == "http://localhost:11235"
    assert config["crawl4ai_timeout"] == 60


def test_web_acquisition_config_valid_searxng_active():
    settings = Settings(
        _env_file=None,
        search_provider="searxng",
        searxng_url="http://localhost:8888",
        crawl4ai_url="http://localhost:11235",
    )
    config = settings.web_acquisition_config
    assert config["search_provider"] == "searxng"
    assert config["searxng_url"] == "http://localhost:8888"
    # JINA_API_KEY is not required when SearXNG is active.
    assert config["jina_api_key"] == ""


def test_searxng_client_missing_url_raises():
    with patch("app.services.web_acquisition.searxng_client.get_settings",
               return_value=Settings(_env_file=None)):
        with pytest.raises(WACfgError, match="SEARXNG_URL"):
            SearXNGClient(base_url="", timeout=30)


def test_crawl4ai_client_missing_url_raises():
    with patch("app.services.web_acquisition.crawl4ai_client.get_settings",
               return_value=Settings(_env_file=None)):
        with pytest.raises(WACfgError, match="CRAWL4AI_URL"):
            Crawl4AIClient(base_url="", timeout=60)


def test_jina_client_missing_key_raises():
    with patch("app.services.web_acquisition.jina_client.get_settings",
               return_value=Settings(_env_file=None)):
        with pytest.raises(WACfgError, match="JINA_API_KEY"):
            JinaClient(base_url="https://s.jina.ai", timeout=30)


# ---------------------------------------------------------------------------
# Client singletons
# ---------------------------------------------------------------------------

def test_get_searxng_client_singleton():
    shutdown_searxng_client()
    try:
        with patch("app.services.web_acquisition.searxng_client.get_settings",
                   return_value=_settings_with_urls()):
            c1 = get_searxng_client()
            c2 = get_searxng_client()
            assert c1 is c2
    finally:
        shutdown_searxng_client()


def test_shutdown_searxng_client_idempotent():
    shutdown_searxng_client()
    shutdown_searxng_client()


def test_get_jina_client_singleton():
    shutdown_jina_client()
    try:
        with patch("app.services.web_acquisition.jina_client.get_settings",
                   return_value=_settings_with_urls()):
            c1 = get_jina_client()
            c2 = get_jina_client()
            assert c1 is c2
    finally:
        shutdown_jina_client()


def test_shutdown_jina_client_idempotent():
    shutdown_jina_client()
    shutdown_jina_client()


def test_get_crawl4ai_client_singleton():
    shutdown_crawl4ai_client()
    try:
        with patch("app.services.web_acquisition.crawl4ai_client.get_settings",
                   return_value=_settings_with_urls()):
            c1 = get_crawl4ai_client()
            c2 = get_crawl4ai_client()
            assert c1 is c2
    finally:
        shutdown_crawl4ai_client()


def test_shutdown_crawl4ai_client_idempotent():
    shutdown_crawl4ai_client()
    shutdown_crawl4ai_client()


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

def test_search_result_fields():
    result = SearchResult(url="https://example.com", title="Example", position=1, source="google")
    assert result.url == "https://example.com"
    assert result.position == 1
    assert result.source == "google"


def test_scrape_result_fields():
    result = ScrapeResult(
        url="https://example.com",
        markdown="# Hello",
        html="<h1>Hello</h1>",
        metadata=ScrapeMetadata(title="Example", status_code=200),
        success=True,
    )
    assert result.url == "https://example.com"
    assert result.markdown == "# Hello"
    assert result.success is True
    assert result.metadata.title == "Example"
    assert result.metadata.status_code == 200


def test_crawl_result_fields():
    result = CrawlResult(
        status="completed",
        pages=5,
        total=5,
        results=[ScrapeResult(url="https://example.com")],
    )
    assert result.status == "completed"
    assert result.pages == 5
    assert len(result.results) == 1


def test_search_data_contract():
    data = SearchData(web=[SearchResult(url="https://example.com", title="Example")])
    assert len(data.web) == 1
    assert len(data.news) == 0
    assert len(data.images) == 0


# ---------------------------------------------------------------------------
# SearXNG client
# ---------------------------------------------------------------------------

def _make_searxng(client: httpx.AsyncClient) -> SearXNGClient:
    return SearXNGClient(base_url="http://localhost:8888", timeout=30, client=client)


@pytest.mark.asyncio
async def test_searxng_search_success():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [
            {"url": "https://example.com/a", "title": "A", "content": "desc a",
             "position": 1, "engine": ["google", "bing"], "category": "web",
             "score": 0.9},
            {"url": "https://example.com/b", "title": "B"},
        ]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    results = await client.search("test query", max_results=10)

    assert len(results) == 2
    assert results[0].url == "https://example.com/a"
    assert results[0].title == "A"
    assert results[0].description == "desc a"
    assert results[0].position == 1
    assert results[0].source == "google,bing"
    assert results[0].extra["score"] == 0.9
    # request uses correct endpoint + params
    call = mock_httpx.get.call_args
    assert call[0][0] == "http://localhost:8888/search"
    assert call[1]["params"]["format"] == "json"
    assert call[1]["params"]["q"] == "test query"
    assert call[1]["params"]["language"] == "en"


@pytest.mark.asyncio
async def test_searxng_search_restricts_engines_when_provided():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [{"url": "https://example.com/a", "title": "A"}]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    results = await client.search("test query", max_results=10, engines=["bing"])

    assert len(results) == 1
    call = mock_httpx.get.call_args
    assert call[1]["params"]["engines"] == "bing"


@pytest.mark.asyncio
async def test_searxng_search_no_engines_param_by_default():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [{"url": "https://example.com/a", "title": "A"}]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    await client.search("test query", max_results=10)

    call = mock_httpx.get.call_args
    assert "engines" not in call[1]["params"]


@pytest.mark.asyncio
async def test_searxng_search_empty_results_is_valid():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"results": []}
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    results = await client.search("nothing", max_results=10)

    assert results == []


@pytest.mark.asyncio
async def test_searxng_search_respects_max_results():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [
            {"url": f"https://example.com/{i}", "title": str(i)} for i in range(20)
        ]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    results = await client.search("test", max_results=5)

    assert len(results) == 5


@pytest.mark.asyncio
async def test_searxng_search_position_defaulted():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [{"url": "https://example.com/a", "title": "A"}]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    results = await client.search("test", max_results=10)

    assert results[0].position == 1


@pytest.mark.asyncio
async def test_searxng_search_skips_invalid_entries():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [
            {"url": "", "title": "no url"},
            {"url": None, "title": "no url"},
            "not a dict",
            {"url": "https://example.com/good", "title": "good"},
        ]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    results = await client.search("test", max_results=10)

    assert len(results) == 1
    assert results[0].url == "https://example.com/good"


@pytest.mark.asyncio
async def test_searxng_search_auth_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 401
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    with pytest.raises(WebAcquisitionAuthError):
        await client.search("test")


@pytest.mark.asyncio
async def test_searxng_search_rate_limit_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 429
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    with pytest.raises(WebAcquisitionRateLimitError):
        await client.search("test")


@pytest.mark.asyncio
async def test_searxng_search_http_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.text = "boom"
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    with pytest.raises(WebAcquisitionAPIError, match="500"):
        await client.search("test")


@pytest.mark.asyncio
async def test_searxng_search_malformed_json():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.side_effect = ValueError("bad json")
    mock_httpx.get.return_value = mock_response

    client = _make_searxng(mock_httpx)
    with pytest.raises(WebAcquisitionAPIError, match="malformed"):
        await client.search("test")


@pytest.mark.asyncio
async def test_searxng_search_timeout():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_httpx.get.side_effect = httpx.TimeoutException("timed out")

    client = _make_searxng(mock_httpx)
    with pytest.raises(WebAcquisitionTimeoutError):
        await client.search("test")


@pytest.mark.asyncio
async def test_searxng_search_network_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_httpx.get.side_effect = httpx.ConnectError("connection refused")

    client = _make_searxng(mock_httpx)
    with pytest.raises(WebAcquisitionNetworkError):
        await client.search("test")


# ---------------------------------------------------------------------------
# Jina client
# ---------------------------------------------------------------------------

def _make_jina(client: httpx.AsyncClient) -> JinaClient:
    return JinaClient(api_key="test-key", base_url="https://s.jina.ai", timeout=30, client=client)


@pytest.mark.asyncio
async def test_jina_search_success_and_normalization():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": [
            {"title": "A", "url": "https://example.com/a", "description": "desc a",
             "position": 1, "category": "web", "source": "jina", "score": 0.9},
            {"title": "B", "url": "https://example.com/b"},
        ]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    results = await client.search("test query")

    assert len(results) == 2
    assert results[0].url == "https://example.com/a"
    assert results[0].title == "A"
    assert results[0].description == "desc a"
    assert results[0].position == 1
    assert results[0].category == "web"
    assert results[0].source == "jina"
    assert results[0].extra["score"] == 0.9
    assert results[0].extra["engine"] == "jina"
    # request uses the configured base URL + the query path segment
    call = mock_httpx.get.call_args
    assert call[0][0] == "https://s.jina.ai/test%20query"
    assert call[1]["headers"]["Authorization"] == "Bearer test-key"
    assert call[1]["headers"]["Accept"] == "application/json"


@pytest.mark.asyncio
async def test_jina_search_sends_bearer_auth():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"data": [{"url": "https://example.com/a", "title": "A"}]}
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    await client.search("test")

    call = mock_httpx.get.call_args
    assert call[1]["headers"]["Authorization"] == "Bearer test-key"


@pytest.mark.asyncio
async def test_jina_search_empty_results_is_valid():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"data": []}
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    results = await client.search("nothing")

    assert results == []


@pytest.mark.asyncio
async def test_jina_search_respects_max_results():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": [
            {"url": f"https://example.com/{i}", "title": str(i)} for i in range(20)
        ]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    results = await client.search("test", max_results=5)

    assert len(results) == 5


@pytest.mark.asyncio
async def test_jina_search_position_defaulted():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": [{"url": "https://example.com/a", "title": "A"}]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    results = await client.search("test")

    assert results[0].position == 1
    assert results[0].source == "jina"


@pytest.mark.asyncio
async def test_jina_search_handles_top_level_list():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = [
        {"url": "https://example.com/a", "title": "A", "content": "snippet a"}
    ]
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    results = await client.search("test")

    assert len(results) == 1
    assert results[0].description == "snippet a"


@pytest.mark.asyncio
async def test_jina_search_skips_malformed_entries():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": [
            {"url": "", "title": "no url"},
            {"url": None, "title": "no url"},
            "not a dict",
            42,
            {"url": "https://example.com/good", "title": "good"},
        ]
    }
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    results = await client.search("test")

    assert len(results) == 1
    assert results[0].url == "https://example.com/good"


@pytest.mark.asyncio
async def test_jina_search_auth_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 401
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    with pytest.raises(WebAcquisitionAuthError):
        await client.search("test")


@pytest.mark.asyncio
async def test_jina_search_forbidden_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 403
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    with pytest.raises(WebAcquisitionAuthError):
        await client.search("test")


@pytest.mark.asyncio
async def test_jina_search_rate_limit_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 429
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    with pytest.raises(WebAcquisitionRateLimitError):
        await client.search("test")


@pytest.mark.asyncio
async def test_jina_search_http_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.text = "boom"
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    with pytest.raises(WebAcquisitionAPIError, match="500"):
        await client.search("test")


@pytest.mark.asyncio
async def test_jina_search_malformed_json():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.side_effect = ValueError("bad json")
    mock_httpx.get.return_value = mock_response

    client = _make_jina(mock_httpx)
    with pytest.raises(WebAcquisitionAPIError, match="malformed"):
        await client.search("test")


@pytest.mark.asyncio
async def test_jina_search_timeout():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_httpx.get.side_effect = httpx.TimeoutException("timed out")

    client = _make_jina(mock_httpx)
    with pytest.raises(WebAcquisitionTimeoutError):
        await client.search("test")


@pytest.mark.asyncio
async def test_jina_search_network_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_httpx.get.side_effect = httpx.ConnectError("connection refused")

    client = _make_jina(mock_httpx)
    with pytest.raises(WebAcquisitionNetworkError):
        await client.search("test")


# ---------------------------------------------------------------------------
# SearchProvider abstraction
# ---------------------------------------------------------------------------

def test_get_search_provider_defaults_to_jina():
    shutdown_search_providers()
    try:
        with patch("app.services.web_acquisition.search_providers.get_settings",
                   return_value=Settings(_env_file=None, search_provider="jina")):
            provider = get_search_provider()
        assert isinstance(provider, JinaSearchProvider)
        assert provider.name == "jina"
    finally:
        shutdown_search_providers()


def test_get_search_provider_selects_searxng():
    shutdown_search_providers()
    try:
        with patch("app.services.web_acquisition.search_providers.get_settings",
                   return_value=Settings(_env_file=None, search_provider="searxng")):
            provider = get_search_provider()
        assert isinstance(provider, SearXNGSearchProvider)
        assert provider.name == "searxng"
    finally:
        shutdown_search_providers()


def test_get_search_provider_name_override():
    shutdown_search_providers()
    try:
        with patch("app.services.web_acquisition.search_providers.get_settings",
                   return_value=Settings(_env_file=None, search_provider="jina")):
            provider = get_search_provider(name="searxng")
        assert isinstance(provider, SearXNGSearchProvider)
    finally:
        shutdown_search_providers()


def test_get_search_provider_unknown_raises():
    shutdown_search_providers()
    try:
        with patch("app.services.web_acquisition.search_providers.get_settings",
                   return_value=Settings(_env_file=None, search_provider="nope")):
            with pytest.raises(ValueError, match="nope"):
                get_search_provider()
    finally:
        shutdown_search_providers()


def test_get_search_provider_singleton():
    shutdown_search_providers()
    try:
        with patch("app.services.web_acquisition.search_providers.get_settings",
                   return_value=Settings(_env_file=None, search_provider="jina")):
            p1 = get_search_provider()
            p2 = get_search_provider()
            assert p1 is p2
    finally:
        shutdown_search_providers()


@pytest.mark.asyncio
async def test_jina_search_provider_delegates_and_ignores_engines():
    mock_jina = AsyncMock()
    mock_jina.search.return_value = [SearchResult(url="https://example.com", title="A")]

    provider = JinaSearchProvider(client=mock_jina)
    results = await provider.search("test", max_results=5, engines=["bing"])

    assert len(results) == 1
    mock_jina.search.assert_awaited_once_with("test", max_results=5, timeout=None)


@pytest.mark.asyncio
async def test_jina_search_provider_uses_default_client():
    shutdown_jina_client()
    shutdown_search_providers()
    try:
        with patch("app.services.web_acquisition.jina_client.get_settings",
                   return_value=_settings_with_urls()):
            provider = JinaSearchProvider()
            assert isinstance(provider._get_client(), JinaClient)
    finally:
        shutdown_jina_client()
        shutdown_search_providers()


@pytest.mark.asyncio
async def test_searxng_search_provider_passes_engines():
    mock_searxng = AsyncMock()
    mock_searxng.search.return_value = []

    provider = SearXNGSearchProvider(client=mock_searxng)
    await provider.search("test", max_results=5, engines=["bing"])

    mock_searxng.search.assert_awaited_once_with(
        "test", max_results=5, timeout=None, engines=["bing"]
    )


@pytest.mark.asyncio
async def test_searxng_search_provider_delegates():
    mock_searxng = AsyncMock()
    mock_searxng.search.return_value = [SearchResult(url="https://example.com", title="A")]

    provider = SearXNGSearchProvider(client=mock_searxng)
    results = await provider.search("test", max_results=3)

    assert len(results) == 1
    mock_searxng.search.assert_awaited_once_with(
        "test", max_results=3, timeout=None, engines=None
    )


# ---------------------------------------------------------------------------
# Crawl4AI client — scrape
# ---------------------------------------------------------------------------

def _make_crawl4ai(client: httpx.AsyncClient) -> Crawl4AIClient:
    return Crawl4AIClient(base_url="http://localhost:11235", timeout=60, client=client)


def _page_dict(url="https://example.com"):
    return {
        "url": url,
        "markdown": "# Page",
        "html": "<h1>Page</h1>",
        "success": True,
        "metadata": {
            "title": "Page Title",
            "description": "desc",
            "language": "en",
            "final_url": url,
            "status_code": 200,
        },
    }


@pytest.mark.asyncio
async def test_crawl4ai_scrape_success_inline():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"results": [_page_dict()]}
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    result = await client.scrape_url("https://example.com")

    assert result.success is True
    assert result.markdown == "# Page"
    assert result.metadata.title == "Page Title"
    assert result.metadata.status_code == 200

    payload = mock_httpx.post.call_args.kwargs["json"]
    assert payload["urls"] == ["https://example.com"]
    assert payload["priority"] == 10
    # lightweight HTTP fetch by default (no magic)
    assert payload["crawler_config"]["params"].get("magic") is None


@pytest.mark.asyncio
async def test_crawl4ai_scrape_dynamic_renders_js():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"results": [_page_dict()]}
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    await client.scrape_url("https://example.com", render_js=True)

    params = mock_httpx.post.call_args.kwargs["json"]["crawler_config"]["params"]
    assert params.get("magic") is True
    assert params.get("simulate_user") is True


@pytest.mark.asyncio
async def test_crawl4ai_scrape_async_task_poll():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)

    submit_response = MagicMock()
    submit_response.status_code = 200
    submit_response.json.return_value = {"task_id": "task-123"}
    mock_httpx.post.return_value = submit_response

    poll_pending = MagicMock()
    poll_pending.status_code = 200
    poll_pending.json.return_value = {"status": "pending"}
    poll_done = MagicMock()
    poll_done.status_code = 200
    poll_done.json.return_value = {
        "status": "completed",
        "result": {"results": [_page_dict()]},
    }
    mock_httpx.get.side_effect = [poll_pending, poll_done]

    client = _make_crawl4ai(mock_httpx)
    with patch("app.services.web_acquisition.crawl4ai_client.asyncio.sleep",
               new=AsyncMock()):
        result = await client.scrape_url("https://example.com")

    assert result.success is True
    assert mock_httpx.get.call_args[0][0] == "http://localhost:11235/task/task-123"


@pytest.mark.asyncio
async def test_crawl4ai_scrape_task_failed():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    submit_response = MagicMock()
    submit_response.status_code = 200
    submit_response.json.return_value = {"task_id": "task-123"}
    mock_httpx.post.return_value = submit_response
    poll_failed = MagicMock()
    poll_failed.status_code = 200
    poll_failed.json.return_value = {"status": "failed", "error": "crawl crashed"}
    mock_httpx.get.return_value = poll_failed

    client = _make_crawl4ai(mock_httpx)
    with patch("app.services.web_acquisition.crawl4ai_client.asyncio.sleep",
               new=AsyncMock()):
        with pytest.raises(WebAcquisitionAPIError, match="crawl crashed"):
            await client.scrape_url("https://example.com")


@pytest.mark.asyncio
async def test_crawl4ai_scrape_async_task_no_pages():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    submit_response = MagicMock()
    submit_response.status_code = 200
    submit_response.json.return_value = {"task_id": "task-123"}
    mock_httpx.post.return_value = submit_response
    poll_done = MagicMock()
    poll_done.status_code = 200
    poll_done.json.return_value = {"status": "completed", "result": {"results": []}}
    mock_httpx.get.return_value = poll_done

    client = _make_crawl4ai(mock_httpx)
    with patch("app.services.web_acquisition.crawl4ai_client.asyncio.sleep",
               new=AsyncMock()):
        result = await client.scrape_url("https://example.com")

    assert result.success is False
    assert result.error is not None


@pytest.mark.asyncio
async def test_crawl4ai_scrape_no_result_no_task_id():
    """Neither results nor task_id in the response is a provider error."""
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"status": "queued"}
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    with pytest.raises(WebAcquisitionAPIError):
        await client.scrape_url("https://example.com")


@pytest.mark.asyncio
async def test_crawl4ai_scrape_auth_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 401
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    with pytest.raises(WebAcquisitionAuthError):
        await client.scrape_url("https://example.com")


@pytest.mark.asyncio
async def test_crawl4ai_scrape_rate_limit_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 429
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    with pytest.raises(WebAcquisitionRateLimitError):
        await client.scrape_url("https://example.com")


@pytest.mark.asyncio
async def test_crawl4ai_scrape_timeout():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_httpx.post.side_effect = httpx.TimeoutException("timed out")

    client = _make_crawl4ai(mock_httpx)
    with pytest.raises(WebAcquisitionTimeoutError):
        await client.scrape_url("https://example.com")


@pytest.mark.asyncio
async def test_crawl4ai_scrape_network_error():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_httpx.post.side_effect = httpx.ConnectError("refused")

    client = _make_crawl4ai(mock_httpx)
    with pytest.raises(WebAcquisitionNetworkError):
        await client.scrape_url("https://example.com")


@pytest.mark.asyncio
async def test_crawl4ai_scrape_failed_page_result():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [{"url": "https://example.com", "success": False,
                     "error_message": "blocked"}]
    }
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    result = await client.scrape_url("https://example.com")

    assert result.success is False
    assert result.error == "blocked"


# ---------------------------------------------------------------------------
# Crawl4AI client — link discovery
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_crawl4ai_discover_links():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [{
            "url": "https://example.com",
            "links": {
                "internal": [
                    {"href": "https://example.com/about", "text": "About"},
                    {"href": "https://example.com/about", "text": "dup"},
                    "ftp://example.com/bad",
                ],
                "external": [
                    {"href": "https://other.com/x", "text": "X"},
                ],
            },
        }]
    }
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    links = await client.discover_links("https://example.com")

    assert len(links) == 2
    assert isinstance(links[0], DiscoveredLink)
    assert links[0].url == "https://example.com/about"
    assert links[0].metadata["bucket"] == "internal"
    assert links[1].url == "https://other.com/x"


@pytest.mark.asyncio
async def test_crawl4ai_discover_links_empty():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [{"url": "https://example.com", "links": {}}]
    }
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    links = await client.discover_links("https://example.com")

    assert links == []


# ---------------------------------------------------------------------------
# Crawl4AI client — crawl
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_crawl4ai_crawl_url():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "results": [_page_dict("https://example.com/p1"), _page_dict("https://example.com/p2")]
    }
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    result = await client.crawl_url("https://example.com", limit=5)

    assert result.status == "completed"
    assert result.pages == 2
    assert len(result.results) == 2

    payload = mock_httpx.post.call_args.kwargs["json"]
    assert payload["max_pages"] == 5
    assert payload["deep_crawl"] is True


@pytest.mark.asyncio
async def test_crawl4ai_crawl_limit_clamped():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"results": [_page_dict("https://example.com/p1")]}
    mock_httpx.post.return_value = mock_response

    client = _make_crawl4ai(mock_httpx)
    result = await client.crawl_url("https://example.com", limit=500)

    assert result.status == "completed"
    payload = mock_httpx.post.call_args.kwargs["json"]
    assert payload["max_pages"] == 50


@pytest.mark.asyncio
async def test_crawl4ai_crawl_no_pages_fails():
    mock_httpx = AsyncMock(spec=httpx.AsyncClient)
    submit_response = MagicMock()
    submit_response.status_code = 200
    submit_response.json.return_value = {"task_id": "task-123"}
    mock_httpx.post.return_value = submit_response
    poll_done = MagicMock()
    poll_done.status_code = 200
    poll_done.json.return_value = {"status": "completed", "result": {"results": []}}
    mock_httpx.get.return_value = poll_done

    client = _make_crawl4ai(mock_httpx)
    with patch("app.services.web_acquisition.crawl4ai_client.asyncio.sleep",
               new=AsyncMock()):
        result = await client.crawl_url("https://example.com", limit=5)

    assert result.status == "failed"
    assert result.error is not None


# ---------------------------------------------------------------------------
# WebAcquisitionService
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_service_search_delegates_to_searxng():
    mock_searxng = AsyncMock()
    mock_searxng.search.return_value = [
        SearchResult(url="https://example.com", title="Example")
    ]
    mock_crawl4ai = AsyncMock()

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    data = await service.search("test query")

    assert isinstance(data, SearchData)
    assert len(data.web) == 1
    mock_searxng.search.assert_called_once()
    call = mock_searxng.search.call_args
    assert call[0][0] == "test query"
    assert call.kwargs["max_results"] == 10


@pytest.mark.asyncio
async def test_service_search_passes_engines_to_searxng():
    mock_searxng = AsyncMock()
    mock_searxng.search.return_value = [
        SearchResult(url="https://example.com", title="Example")
    ]
    mock_crawl4ai = AsyncMock()

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    data = await service.search("test query", engines=["bing"])

    assert isinstance(data, SearchData)
    assert len(data.web) == 1
    call = mock_searxng.search.call_args
    assert call.kwargs["engines"] == ["bing"]


@pytest.mark.asyncio
async def test_service_search_delegates_to_search_provider():
    mock_provider = AsyncMock(spec=SearchProvider)
    mock_provider.search.return_value = [
        SearchResult(url="https://example.com", title="Example")
    ]
    mock_crawl4ai = AsyncMock()

    service = WebAcquisitionClient(search_provider=mock_provider, crawl4ai_client=mock_crawl4ai)
    data = await service.search("test query")

    assert isinstance(data, SearchData)
    assert len(data.web) == 1
    mock_provider.search.assert_awaited_once()
    call = mock_provider.search.call_args
    assert call[0][0] == "test query"
    assert call.kwargs["max_results"] == 10


@pytest.mark.asyncio
async def test_service_search_provider_propagates_errors():
    mock_provider = AsyncMock(spec=SearchProvider)
    mock_provider.search.side_effect = WebAcquisitionTimeoutError("slow")
    mock_crawl4ai = AsyncMock()

    service = WebAcquisitionClient(search_provider=mock_provider, crawl4ai_client=mock_crawl4ai)
    with pytest.raises(WebAcquisitionTimeoutError):
        await service.search("test")


@pytest.mark.asyncio
async def test_service_search_propagates_errors():
    mock_searxng = AsyncMock()
    mock_searxng.search.side_effect = WebAcquisitionAuthError("bad key")
    mock_crawl4ai = AsyncMock()

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    with pytest.raises(WebAcquisitionAuthError):
        await service.search("test")


@pytest.mark.asyncio
async def test_service_scrape_delegates_to_crawl4ai():
    mock_searxng = AsyncMock()
    mock_crawl4ai = AsyncMock()
    mock_crawl4ai.scrape_url.return_value = ScrapeResult(
        url="https://example.com", markdown="# Test", success=True
    )

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    result = await service.scrape_url("https://example.com")

    assert result.success is True
    mock_crawl4ai.scrape_url.assert_called_once()
    call_kwargs = mock_crawl4ai.scrape_url.call_args.kwargs
    assert call_kwargs["formats"] is None


@pytest.mark.asyncio
async def test_service_crawl_delegates_to_crawl4ai():
    mock_searxng = AsyncMock()
    mock_crawl4ai = AsyncMock()
    mock_crawl4ai.crawl_url.return_value = CrawlResult(status="completed", pages=1, total=5)

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    result = await service.crawl_url("https://example.com", limit=5)

    assert result.status == "completed"
    mock_crawl4ai.crawl_url.assert_called_once()
    assert mock_crawl4ai.crawl_url.call_args.kwargs["limit"] == 5


@pytest.mark.asyncio
async def test_service_discover_links_delegates_to_crawl4ai():
    mock_searxng = AsyncMock()
    mock_crawl4ai = AsyncMock()
    mock_crawl4ai.discover_links.return_value = [
        DiscoveredLink(url="https://example.com/a")
    ]

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    links = await service.discover_links("https://example.com")

    assert len(links) == 1
    mock_crawl4ai.discover_links.assert_called_once()


@pytest.mark.asyncio
async def test_service_search_creates_langfuse_observation():
    mock_searxng = AsyncMock()
    mock_searxng.search.return_value = [SearchResult(url="https://example.com", title="Example")]
    mock_crawl4ai = AsyncMock()

    mock_lf = MagicMock()
    mock_span = MagicMock()
    mock_lf.start_observation.return_value = mock_span

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    with patch("app.services.web_acquisition.service._get_langfuse_client", return_value=mock_lf):
        data = await service.search("test query")

    assert len(data.web) == 1
    mock_lf.start_observation.assert_called_once()
    call_kwargs = mock_lf.start_observation.call_args.kwargs
    assert call_kwargs["name"] == "web_acquisition.search"
    assert call_kwargs["as_type"] == "tool"
    mock_span.update.assert_called_once()


@pytest.mark.asyncio
async def test_service_search_unaffected_when_langfuse_disabled():
    mock_searxng = AsyncMock()
    mock_searxng.search.return_value = [SearchResult(url="https://example.com", title="Example")]
    mock_crawl4ai = AsyncMock()

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    with patch("app.services.web_acquisition.service._get_langfuse_client", return_value=None):
        data = await service.search("test query")

    assert len(data.web) == 1


@pytest.mark.asyncio
async def test_service_search_unaffected_when_langfuse_unavailable():
    mock_searxng = AsyncMock()
    mock_searxng.search.return_value = [SearchResult(url="https://example.com", title="Example")]
    mock_crawl4ai = AsyncMock()

    mock_lf = MagicMock()
    mock_lf.start_observation.side_effect = Exception("langfuse down")

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    with patch("app.services.web_acquisition.service._get_langfuse_client", return_value=mock_lf):
        data = await service.search("test query")

    assert len(data.web) == 1


@pytest.mark.asyncio
async def test_service_scrape_records_error_in_langfuse():
    mock_searxng = AsyncMock()
    mock_crawl4ai = AsyncMock()
    mock_crawl4ai.scrape_url.side_effect = WebAcquisitionAuthError("bad key")

    mock_lf = MagicMock()
    mock_span = MagicMock()
    mock_lf.start_observation.return_value = mock_span

    service = WebAcquisitionClient(searxng_client=mock_searxng, crawl4ai_client=mock_crawl4ai)
    with patch("app.services.web_acquisition.service._get_langfuse_client", return_value=mock_lf):
        with pytest.raises(WebAcquisitionAuthError):
            await service.scrape_url("https://example.com")

    mock_span.update.assert_called_once()
    call_kwargs = mock_span.update.call_args.kwargs
    assert call_kwargs["level"] == "ERROR"
    assert call_kwargs["output"]["success"] is False


def test_get_web_acquisition_service_singleton():
    shutdown_web_acquisition()
    try:
        s1 = get_web_acquisition_service()
        s2 = get_web_acquisition_service()
        assert s1 is s2
    finally:
        shutdown_web_acquisition()


def test_shutdown_web_acquisition_idempotent():
    shutdown_web_acquisition()
    shutdown_web_acquisition()


# ---------------------------------------------------------------------------
# TrailSearch orchestration
# ---------------------------------------------------------------------------

def _ts(web_acquisition=None, **kwargs):
    return TrailSearch(web_acquisition=web_acquisition, **kwargs)


@pytest.mark.asyncio
async def test_trail_search_normalizes_and_dedups():
    mock_service = AsyncMock()
    mock_service.search.return_value = SearchData(
        web=[
            SearchResult(url="https://example.com/page", title="P1", position=1),
            SearchResult(url="https://EXAMPLE.com/page", title="P2", position=2),
            SearchResult(url="https://example.com/page#frag", title="P3", position=3),
        ]
    )

    ts = _ts(mock_service)
    results = await ts.search("test")

    assert len(results) == 1
    assert results[0].url == "https://example.com/page"
    assert results[0].title == "P1"
    mock_service.search.assert_called_once_with(
        "test",
        source_types=["web"],
        limit=10,
        timeout=None,
        engines=None,
    )


@pytest.mark.asyncio
async def test_trail_search_respects_max_results():
    mock_service = AsyncMock()
    mock_service.search.return_value = SearchData(
        web=[SearchResult(url=f"https://example.com/{i}", title=str(i), position=i)
             for i in range(1, 21)]
    )

    ts = _ts(mock_service, max_results=5)
    results = await ts.search("test")

    assert len(results) == 5


@pytest.mark.asyncio
async def test_trail_search_ranks_positioned_first():
    mock_service = AsyncMock()
    mock_service.search.return_value = SearchData(
        web=[
            SearchResult(url="https://example.com/unranked", title="U", position=None),
            SearchResult(url="https://example.com/rank2", title="R2", position=2),
            SearchResult(url="https://example.com/rank1", title="R1", position=1),
        ]
    )

    ts = _ts(mock_service)
    results = await ts.search("test")

    assert [r.title for r in results] == ["R1", "R2", "U"]


@pytest.mark.asyncio
async def test_trail_search_uses_cache():
    mock_service = AsyncMock()
    mock_service.search.return_value = SearchData(
        web=[SearchResult(url="https://example.com", title="T")]
    )

    ts = _ts(mock_service)
    r1 = await ts.search("test")
    r2 = await ts.search("test")

    assert r1 == r2
    assert mock_service.search.call_count == 1


@pytest.mark.asyncio
async def test_trail_search_clears_cache():
    mock_service = AsyncMock()
    mock_service.search.return_value = SearchData(
        web=[SearchResult(url="https://example.com", title="T")]
    )

    ts = _ts(mock_service)
    await ts.search("test")
    ts.clear_cache()
    await ts.search("test")

    assert mock_service.search.call_count == 2


@pytest.mark.asyncio
async def test_trail_search_cache_bound_by_ttl():
    mock_service = AsyncMock()
    mock_service.search.return_value = SearchData(
        web=[SearchResult(url="https://example.com", title="T")]
    )

    ts = _ts(mock_service, cache_ttl_s=0)
    await ts.search("test")
    await ts.search("test")

    assert mock_service.search.call_count == 2


@pytest.mark.asyncio
async def test_trail_search_empty_is_valid():
    mock_service = AsyncMock()
    mock_service.search.return_value = SearchData(web=[])

    ts = _ts(mock_service)
    results = await ts.search("nothing")

    assert results == []


@pytest.mark.asyncio
async def test_trail_search_re_raises_transient_errors():
    mock_service = AsyncMock()
    mock_service.search.side_effect = WebAcquisitionTimeoutError("slow")

    ts = _ts(mock_service)
    with pytest.raises(WebAcquisitionTimeoutError):
        await ts.search("test")


@pytest.mark.asyncio
async def test_trail_search_re_raises_systemic_errors():
    mock_service = AsyncMock()
    mock_service.search.side_effect = WebAcquisitionAuthError("bad key")

    ts = _ts(mock_service)
    with pytest.raises(WebAcquisitionAuthError):
        await ts.search("test")


def test_trail_search_uses_default_service():
    shutdown_web_acquisition()
    ts = TrailSearch()
    assert ts._web_acquisition is None
    shutdown_web_acquisition()


def test_get_trail_search_singleton():
    shutdown_trail_search()
    try:
        s1 = get_trail_search()
        s2 = get_trail_search()
        assert s1 is s2
    finally:
        shutdown_trail_search()


def test_shutdown_trail_search_idempotent():
    shutdown_trail_search()
    shutdown_trail_search()