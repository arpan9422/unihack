"""TrailSearch — internal web retrieval orchestration library.

Public API::

    from app.services.trailsearch import TrailSearch, get_trail_search

    trail = get_trail_search()
    results = await trail.search("widget pump specifications", max_results=10)
"""
from app.services.trailsearch.trailsearch import (
    TrailSearch,
    TrailSearchError,
    get_trail_search,
    shutdown_trail_search,
)

__all__ = [
    "TrailSearch",
    "TrailSearchError",
    "get_trail_search",
    "shutdown_trail_search",
]