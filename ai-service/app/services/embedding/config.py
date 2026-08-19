"""Embedding service configuration and provider factory.

Configuration for embedding providers. Reads from environment variables
using the existing config mechanism. The factory function creates the
appropriate provider based on EMBEDDING_PROVIDER.

Environment variables:
    EMBEDDING_PROVIDER: Provider name ("in_memory", "ollama", "sentence_transformers").
    EMBEDDING_MODEL: Embedding model name.
    EMBEDDING_DIMENSION: Expected embedding dimension.
    EMBEDDING_BASE_URL: API base URL (provider-specific).
    EMBEDDING_API_KEY: API key (if required).
    EMBEDDING_TIMEOUT: Request timeout in seconds.
    EMBEDDING_DEVICE: Device for sentence-transformers ("cpu", "cuda", "mps", or auto).
"""
from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class EmbeddingConfig(BaseModel):
    """Configuration for embedding service.

    Attributes:
        provider: Embedding provider name (e.g., "ollama", "sentence_transformers", "in_memory").
        model: Embedding model name.
        dimension: Expected embedding dimension.
        base_url: Base URL for the embedding API (provider-specific).
        api_key: API key (if required). Never stored in logs/metadata.
        timeout: Request timeout in seconds.
        device: Device for sentence-transformers (provider-specific).
    """
    provider: str = Field(default="in_memory", description="Embedding provider")
    model: str = Field(default="nomic-embed-text", description="Embedding model name")
    dimension: int = Field(default=768, ge=1, description="Embedding dimension")
    base_url: Optional[str] = Field(default=None, description="API base URL")
    api_key: Optional[str] = Field(default=None, description="API key (if required)")
    timeout: float = Field(default=30.0, gt=0, description="Timeout in seconds")
    device: Optional[str] = Field(default=None, description="Device for sentence-transformers")

    class Config:
        frozen = True


def get_embedding_config() -> EmbeddingConfig:
    """Get embedding configuration from environment.

    Returns:
        EmbeddingConfig instance.
    """
    import os

    return EmbeddingConfig(
        provider=os.getenv("EMBEDDING_PROVIDER", "in_memory"),
        model=os.getenv("EMBEDDING_MODEL", "nomic-embed-text"),
        dimension=int(os.getenv("EMBEDDING_DIMENSION", "768")),
        base_url=os.getenv("EMBEDDING_BASE_URL"),
        api_key=os.getenv("EMBEDDING_API_KEY"),
        timeout=float(os.getenv("EMBEDDING_TIMEOUT", "30.0")),
        device=os.getenv("EMBEDDING_DEVICE"),
    )


def get_embedding_service() -> "EmbeddingService":
    """Create the configured embedding service provider.

    Factory function that creates the appropriate EmbeddingService implementation
    based on EMBEDDING_PROVIDER. This is the only way production code
    should obtain an EmbeddingService instance.

    Provider selection:
        - "in_memory": InMemoryEmbeddingService (development/testing only)
        - "ollama": OllamaEmbeddingService
        - "sentence_transformers": SentenceTransformerEmbeddingService (production)

    Returns:
        Configured EmbeddingService instance.

    Raises:
        ValueError: If EMBEDDING_PROVIDER is not a recognized provider.
    """
    config = get_embedding_config()

    if config.provider == "in_memory":
        from app.services.embedding.in_memory import InMemoryEmbeddingService
        return InMemoryEmbeddingService(dimension=config.dimension, model=config.model)

    if config.provider == "ollama":
        from app.services.embedding.ollama_provider import OllamaEmbeddingService
        return OllamaEmbeddingService(
            api_key=config.api_key or "",
            base_url=config.base_url or "https://ollama.com",
            model=config.model,
            dimension=config.dimension,
            timeout=int(config.timeout),
        )

    if config.provider == "sentence_transformers":
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )
        return SentenceTransformerEmbeddingService(
            model=config.model,
            dimension=config.dimension,
            device=config.device,
        )

    raise ValueError(
        f"Unknown EMBEDDING_PROVIDER: '{config.provider}'. "
        f"Supported providers: 'in_memory', 'ollama', 'sentence_transformers'. "
        "Set EMBEDDING_PROVIDER to one of these values."
    )
