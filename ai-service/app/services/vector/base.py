"""Vector store abstraction.

Defines the abstract base class for vector storage providers.
All vector store implementations must implement this interface.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from app.services.vector.models import SearchResult, VectorRecord


class VectorStore(ABC):
    """Abstract base class for vector stores.

    Provider-specific code should be behind this abstraction.
    Operations are provider-independent.
    """

    @abstractmethod
    def upsert(self, records: List[VectorRecord]) -> int:
        """Insert or update vector records.

        Args:
            records: List of vector records to upsert.

        Returns:
            Number of records successfully upserted.
        """
        ...

    @abstractmethod
    def search(
        self,
        embedding: List[float],
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search for similar vectors.

        Args:
            embedding: Query embedding vector.
            top_k: Number of results to return.
            filters: Optional filters (e.g., document_id, source_url).

        Returns:
            List of search results ordered by score descending.
        """
        ...

    @abstractmethod
    def delete(
        self,
        chunk_ids: Optional[List[str]] = None,
        document_id: Optional[str] = None,
        source_url: Optional[str] = None,
    ) -> int:
        """Delete vector records.

        At least one filter must be provided.

        Args:
            chunk_ids: Optional list of chunk IDs to delete.
            document_id: Optional document ID to delete all chunks for.
            source_url: Optional source URL to delete all chunks for.

        Returns:
            Number of records deleted.
        """
        ...

    @abstractmethod
    def count(
        self,
        document_id: Optional[str] = None,
        source_url: Optional[str] = None,
    ) -> int:
        """Count vectors in the store.

        Args:
            document_id: Optional filter by document ID.
            source_url: Optional filter by source URL.

        Returns:
            Number of vectors matching the filter.
        """
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the vector store is available.

        Returns:
            True if the store can be used.
        """
        ...

    @abstractmethod
    def clear(self) -> int:
        """Clear all vectors from the store.

        Returns:
            Number of records deleted.
        """
        ...


class VectorStoreError(Exception):
    """Base exception for vector store errors."""


class VectorStoreNotAvailableError(VectorStoreError):
    """Raised when the vector store is not available."""


class VectorStoreOperationError(VectorStoreError):
    """Raised when a vector store operation fails."""
