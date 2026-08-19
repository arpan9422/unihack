"""Vector store configuration and provider factory.

Configuration for vector store providers. Reads from environment variables
using the existing config mechanism. The factory function creates the
appropriate provider based on VECTOR_STORE_PROVIDER.

Environment variables:
    VECTOR_STORE_PROVIDER: Provider name ("in_memory", "pinecone", "qdrant").
    VECTOR_STORE_URL: Connection URL (provider-specific).
    VECTOR_STORE_API_KEY: API key (if required).
    VECTOR_STORE_COLLECTION: Collection/index name.
    VECTOR_STORE_DIMENSION: Vector dimension (must match embedding model output).
    VECTOR_STORE_TIMEOUT: Request timeout in seconds.
"""
from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class VectorStoreConfig(BaseModel):
    """Configuration for vector store.

    Attributes:
        provider: Vector store provider name (e.g., "in_memory", "pinecone", "qdrant").
        url: Connection URL (provider-specific).
        api_key: API key (if required). Never stored in logs/metadata.
        collection: Collection/index name.
        dimension: Expected vector dimension.
        timeout: Request timeout in seconds.
    """
    provider: str = Field(default="in_memory", description="Vector store provider")
    url: Optional[str] = Field(default=None, description="Connection URL")
    api_key: Optional[str] = Field(default=None, description="API key (if required)")
    collection: str = Field(default="chunks", description="Collection name")
    dimension: int = Field(default=768, ge=1, description="Vector dimension")
    timeout: float = Field(default=30.0, gt=0, description="Timeout in seconds")

    class Config:
        frozen = True


def get_vector_store_config() -> VectorStoreConfig:
    """Get vector store configuration from environment.

    Returns:
        VectorStoreConfig instance.
    """
    import os

    return VectorStoreConfig(
        provider=os.getenv("VECTOR_STORE_PROVIDER", "in_memory"),
        url=os.getenv("VECTOR_STORE_URL"),
        api_key=os.getenv("VECTOR_STORE_API_KEY"),
        collection=os.getenv("VECTOR_STORE_COLLECTION", "chunks"),
        dimension=int(os.getenv("VECTOR_STORE_DIMENSION", "768")),
        timeout=float(os.getenv("VECTOR_STORE_TIMEOUT", "30.0")),
    )


def get_vector_store() -> "VectorStore":
    """Create the configured vector store provider.

    Factory function that creates the appropriate VectorStore implementation
    based on VECTOR_STORE_PROVIDER. This is the only way production code
    should obtain a VectorStore instance.

    Provider selection:
        - "in_memory": InMemoryVectorStore (development/testing only)
        - "pinecone": PineconeVectorStore (optional)
        - "qdrant": QdrantVectorStore (production)

    Returns:
        Configured VectorStore instance.

    Raises:
        ValueError: If VECTOR_STORE_PROVIDER is not a recognized provider.
    """
    from app.services.vector.config import get_vector_store_config

    config = get_vector_store_config()

    if config.provider == "in_memory":
        from app.services.vector.in_memory import InMemoryVectorStore
        return InMemoryVectorStore()

    if config.provider == "pinecone":
        from app.services.vector.pinecone import PineconeVectorStore
        return PineconeVectorStore(config)

    if config.provider == "qdrant":
        from app.services.vector.qdrant import QdrantVectorStore
        return QdrantVectorStore(config)

    raise ValueError(
        f"Unknown VECTOR_STORE_PROVIDER: '{config.provider}'. "
        f"Supported providers: 'in_memory', 'pinecone', 'qdrant'. "
        "Set VECTOR_STORE_PROVIDER to one of these values."
    )
