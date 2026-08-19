"""Embedding service abstraction.

Defines the abstract base class for embedding providers.
All embedding implementations must implement this interface.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from app.services.embedding.models import EmbeddingRecord, EmbeddingResult


class EmbeddingService(ABC):
    """Abstract base class for embedding services.

    All embedding providers must implement the embed_text and embed_chunks
    methods. Provider-specific code should be behind this abstraction.
    """

    @abstractmethod
    def embed_text(
        self,
        text: str,
        document_id: str = "",
        source_url: str = "",
        chunk_id: str = "",
        metadata: Optional[dict] = None,
    ) -> EmbeddingRecord:
        """Embed a single text string.

        Args:
            text: Text to embed.
            document_id: Document identifier for provenance.
            source_url: Source URL for provenance.
            chunk_id: Chunk identifier for provenance.
            metadata: Additional metadata.

        Returns:
            EmbeddingRecord with the embedding vector.

        Raises:
            EmbeddingError: If embedding fails.
        """
        ...

    @abstractmethod
    def embed_texts(
        self,
        texts: List[str],
        document_id: str = "",
        source_url: str = "",
        chunk_ids: Optional[List[str]] = None,
        metadata: Optional[dict] = None,
    ) -> EmbeddingResult:
        """Embed multiple text strings.

        Args:
            texts: List of texts to embed.
            document_id: Document identifier for provenance.
            source_url: Source URL for provenance.
            chunk_ids: Optional list of chunk identifiers.
            metadata: Additional metadata.

        Returns:
            EmbeddingResult with all embedding records.

        Raises:
            EmbeddingError: If embedding fails.
        """
        ...

    @abstractmethod
    def get_dimension(self) -> int:
        """Return the embedding dimension.

        Returns:
            Dimension of the embedding vectors.
        """
        ...

    @abstractmethod
    def get_model_name(self) -> str:
        """Return the embedding model name.

        Returns:
            Name of the embedding model.
        """
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the embedding service is available.

        Returns:
            True if the service can be used.
        """
        ...


class EmbeddingError(Exception):
    """Base exception for embedding errors."""


class EmbeddingNotAvailableError(EmbeddingError):
    """Raised when the embedding service is not available."""


class EmbeddingFailedError(EmbeddingError):
    """Raised when embedding fails."""
