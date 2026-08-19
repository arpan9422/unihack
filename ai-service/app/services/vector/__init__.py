"""Vector store abstraction layer.

This module provides a provider-independent abstraction for vector storage
and retrieval. The default implementation is in-memory for testing,
with a production Pinecone implementation available.

Provider selection via factory::

    from app.services.vector import get_vector_store
    vector_store = get_vector_store()  # Uses VECTOR_STORE_PROVIDER env var

Architecture::

    EmbeddingRecord
        ↓
    VectorStore.upsert()
        ↓
    Vector Store (provider-specific)
        ↓
    VectorStore.search() → List[SearchResult]
        ↓
    RetrievalResult (with full provenance)
"""
from app.services.vector.base import VectorStore
from app.services.vector.config import VectorStoreConfig, get_vector_store_config, get_vector_store
from app.services.vector.in_memory import InMemoryVectorStore
from app.services.vector.models import (
    RetrievalResult,
    SearchResult,
    VectorRecord,
)

__all__ = [
    "InMemoryVectorStore",
    "RetrievalResult",
    "SearchResult",
    "VectorRecord",
    "VectorStore",
    "VectorStoreConfig",
    "get_vector_store",
    "get_vector_store_config",
]
