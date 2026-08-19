"""Neo4j service abstraction layer.

Provides a provider-independent interface for knowledge graph operations.

Usage::

    from app.services.neo4j import get_neo4j_service

    # Returns InMemoryGraphStore for testing, or Neo4jAuraProvider
    # when NEO4J_URI points to a real instance.
    neo4j = get_neo4j_service()
    await neo4j.connect()
"""
from app.services.neo4j.base import (
    Neo4jService,
    Neo4jConnectionError,
    Neo4jConfigurationError,
)
from app.services.neo4j.config import Neo4jConfig
from app.services.neo4j.in_memory import InMemoryGraphStore
from app.services.neo4j.aura_provider import Neo4jAuraProvider

__all__ = [
    "Neo4jService",
    "Neo4jConnectionError",
    "Neo4jConfigurationError",
    "Neo4jConfig",
    "InMemoryGraphStore",
    "Neo4jAuraProvider",
    "get_neo4j_service",
]


# ---------------------------------------------------------------------------
# Provider factory
# ---------------------------------------------------------------------------

def get_neo4j_service() -> Neo4jService:
    """Return the appropriate Neo4j service provider.

    Selection logic:
    - If ``NEO4J_URI`` is set and is NOT ``bolt://localhost:7687``
      (the default), return ``Neo4jAuraProvider``.
    - Otherwise return ``InMemoryGraphStore``.

    This keeps InMemoryGraphStore as the default for local development
    and testing, while the real Aura provider is selected automatically
    when a remote URI is configured.
    """
    config = Neo4jConfig.from_env()
    # If the URI is the default localhost, use in-memory for safety
    if config.uri == "bolt://localhost:7687" or not config.uri:
        return InMemoryGraphStore()
    # Otherwise use the real Aura provider
    return Neo4jAuraProvider(config=config)
