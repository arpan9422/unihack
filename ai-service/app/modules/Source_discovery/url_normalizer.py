"""URL normalization for Source Discovery.

Provides deterministic, offline URL normalization for source URLs.
This utility produces a safe canonical URL for web acquisition
operations and source persistence.

All normalization is purely string-based:
- scheme normalization
- hostname case normalization
- fragment removal
- default port removal
- credential rejection

No network requests are made. No external services are called.
"""
from __future__ import annotations

from urllib.parse import urlparse, urlunparse


class InvalidSourceUrlError(ValueError):
    """Raised when a URL is invalid for source discovery."""


# Default ports for HTTP schemes
_DEFAULT_PORTS = {
    "http": 80,
    "https": 443,
}

# Allowed schemes
_ALLOWED_SCHEMES = {"http", "https"}


def normalize_source_url(url: str) -> str:
    """Normalize a URL to a safe canonical form for source discovery.

    This function is deterministic — no network requests are made.

    Normalization rules:
    - Reject empty/whitespace, malformed, or unsupported URLs
    - Reject URLs with credentials (username:password)
    - Normalize scheme to lowercase
    - Normalize hostname to lowercase
    - Remove URL fragments (#section)
    - Remove default ports (80 for http, 443 for https)
    - Preserve path, query parameters, and non-default ports
    - Preserve international domain names

    Args:
        url: The URL to normalize.

    Returns:
        Normalized canonical URL string.

    Raises:
        InvalidSourceUrlError: If the URL is invalid or unsupported.
    """
    # Validate input
    if not url or not isinstance(url, str):
        raise InvalidSourceUrlError("URL must be a non-empty string")

    url = url.strip()
    if not url:
        raise InvalidSourceUrlError("URL must not be empty or whitespace-only")

    # Parse the URL
    try:
        parsed = urlparse(url)
    except Exception as exc:
        raise InvalidSourceUrlError(f"Malformed URL: {exc}") from exc

    # Validate scheme
    scheme = parsed.scheme.lower() if parsed.scheme else ""
    if not scheme:
        raise InvalidSourceUrlError("URL must have a scheme (http:// or https://)")
    if scheme not in _ALLOWED_SCHEMES:
        raise InvalidSourceUrlError(
            f"Unsupported scheme '{scheme}'. Only http and https are allowed."
        )

    # Validate hostname
    hostname = parsed.hostname
    if not hostname:
        raise InvalidSourceUrlError("URL must have a hostname")

    # Reject credentials
    if parsed.username or parsed.password:
        raise InvalidSourceUrlError(
            "URLs with credentials (username/password) are not allowed"
        )

    # Normalize hostname to lowercase
    hostname = hostname.lower()

    # Normalize port
    port = parsed.port
    default_port = _DEFAULT_PORTS.get(scheme)
    if port is not None and port == default_port:
        port = None  # Remove default port

    # Reconstruct netloc
    if port is not None:
        netloc = f"{hostname}:{port}"
    else:
        netloc = hostname

    # Preserve path (handle root path)
    path = parsed.path
    if not path:
        path = "/"

    # Reconstruct URL without fragment
    normalized = urlunparse((
        scheme,
        netloc,
        path,
        parsed.params,
        parsed.query,
        "",  # Remove fragment
    ))

    return normalized
