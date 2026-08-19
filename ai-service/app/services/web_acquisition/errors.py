"""Web acquisition error taxonomy.

Provider-independent error types raised by the web acquisition boundary
(SearXNG + Crawl4AI clients) and normalized by the service layer.

The taxonomy preserves the systemic/transient split previously provided by
the Firecrawl service so downstream error-handling semantics (Source
Discovery SearchExecutor, Web Interaction, Evidence Acquisition) are
unchanged:

- Systemic errors (stop execution): auth, rate limit, API/configuration.
- Transient errors (continue with remaining work): timeout, network.

Infrastructure failures are NEVER silently converted into successful empty
results.
"""
from __future__ import annotations


class WebAcquisitionError(Exception):
    """Base exception for web acquisition errors."""


class WebAcquisitionConfigurationError(WebAcquisitionError):
    """Web acquisition is misconfigured (missing/invalid settings)."""


class WebAcquisitionAuthError(WebAcquisitionError):
    """Authentication/authorization failed (systemic)."""


class WebAcquisitionRateLimitError(WebAcquisitionError):
    """Rate limit exceeded (systemic)."""


class WebAcquisitionTimeoutError(WebAcquisitionError):
    """Request timed out (transient)."""


class WebAcquisitionNetworkError(WebAcquisitionError):
    """Network/connectivity failure (transient)."""


class WebAcquisitionAPIError(WebAcquisitionError):
    """Provider returned an error or a malformed response (systemic)."""