"""Web acquisition boundary — provider-independent interface.

Public API::

    from app.services.web_acquisition import (
        get_web_acquisition_service,
        WebAcquisitionService,
        ScrapeResult,
        SearchData,
    )

    service = get_web_acquisition_service()
    search = await service.search("widget pump", limit=10)
    page = await service.scrape_url("https://example.com")
"""

from app.services.web_acquisition.errors import (
    WebAcquisitionAPIError,
    WebAcquisitionAuthError,
    WebAcquisitionConfigurationError,
    WebAcquisitionError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)
from app.services.web_acquisition.firecrawl_client import (
    FirecrawlSearchClient,
    get_firecrawl_client,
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
    FirecrawlSearchProvider,
    SearchProvider,
    get_search_provider,
    shutdown_search_providers,
)
from app.services.web_acquisition.service import (
    WebAcquisitionClient,
    WebAcquisitionService,
    get_web_acquisition_service,
    shutdown_web_acquisition,
)

__all__ = [
    # Service
    "WebAcquisitionService",
    "WebAcquisitionClient",
    "get_web_acquisition_service",
    "shutdown_web_acquisition",
    # Search providers
    "SearchProvider",
    "FirecrawlSearchProvider",
    "get_search_provider",
    "shutdown_search_providers",
    # Firecrawl
    "FirecrawlSearchClient",
    "get_firecrawl_client",

    # Errors
    "WebAcquisitionError",
    "WebAcquisitionConfigurationError",
    "WebAcquisitionAuthError",
    "WebAcquisitionRateLimitError",
    "WebAcquisitionTimeoutError",
    "WebAcquisitionNetworkError",
    "WebAcquisitionAPIError",
    # Models
    "SearchData",
    "SearchResult",
    "ScrapeResult",
    "ScrapeMetadata",
    "CrawlResult",
    "DiscoveredLink",
]