"""Embedding service abstraction layer.

This module provides a provider-independent abstraction for generating
text embeddings. The default implementation uses Ollama for embedding
generation, with an InMemory implementation available for testing.

Provider selection via factory::

    from app.services.embedding import get_embedding_service
    embedding_service = get_embedding_service()  # Uses EMBEDDING_PROVIDER env var

Architecture::

    ParsedChunk text
        ↓
    EmbeddingService.embed_chunks()
        ↓
    List[EmbeddingRecord] (with chunk/document provenance)
        ↓
    VectorStore.upsert()
"""
from app.services.embedding.base import EmbeddingService
from app.services.embedding.config import EmbeddingConfig, get_embedding_config, get_embedding_service
from app.services.embedding.in_memory import InMemoryEmbeddingService
from app.services.embedding.models import EmbeddingRecord, EmbeddingResult
from app.services.embedding.ollama_provider import OllamaEmbeddingService

__all__ = [
    "EmbeddingConfig",
    "EmbeddingRecord",
    "EmbeddingResult",
    "EmbeddingService",
    "InMemoryEmbeddingService",
    "OllamaEmbeddingService",
    "get_embedding_config",
    "get_embedding_service",
]
