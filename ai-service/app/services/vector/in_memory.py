"""In-memory vector store for testing.

Provides a deterministic vector store that does not require
any external dependencies. Used for unit tests and development.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from app.services.vector.base import VectorStore
from app.services.vector.models import SearchResult, VectorRecord


class InMemoryVectorStore(VectorStore):
    """In-memory vector store.

    Stores vectors in a dictionary. Supports cosine similarity search.
    Not suitable for production use — designed for testing only.
    """

    def __init__(self) -> None:
        """Initialize in-memory vector store."""
        self._vectors: Dict[str, VectorRecord] = {}

    def _cosine_similarity(
        self, vec_a: List[float], vec_b: List[float]
    ) -> float:
        """Compute cosine similarity between two vectors.

        Args:
            vec_a: First vector.
            vec_b: Second vector.

        Returns:
            Cosine similarity score.
        """
        if len(vec_a) != len(vec_b):
            return 0.0

        dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
        norm_a = math.sqrt(sum(a * a for a in vec_a))
        norm_b = math.sqrt(sum(b * b for b in vec_b))

        if norm_a == 0 or norm_b == 0:
            return 0.0

        return dot_product / (norm_a * norm_b)

    def upsert(self, records: List[VectorRecord]) -> int:
        """Insert or update vector records.

        Args:
            records: List of vector records to upsert.

        Returns:
            Number of records upserted.
        """
        count = 0
        for record in records:
            self._vectors[record.chunk_id] = record
            count += 1
        return count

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
            filters: Optional filters.

        Returns:
            List of search results ordered by score descending.
        """
        results: List[SearchResult] = []

        for record in self._vectors.values():
            # Apply filters
            if filters:
                if "document_id" in filters:
                    if record.document_id != filters["document_id"]:
                        continue
                if "source_url" in filters:
                    if record.source_url != filters["source_url"]:
                        continue
                if "page_number" in filters:
                    if record.page_number != filters["page_number"]:
                        continue

            # Compute similarity
            score = self._cosine_similarity(embedding, record.embedding)

            results.append(
                SearchResult(
                    chunk_id=record.chunk_id,
                    document_id=record.document_id,
                    source_url=record.source_url,
                    text=record.text,
                    score=score,
                    page_number=record.page_number,
                    section=record.section,
                    chunk_index=record.chunk_index,
                    total_chunks=record.total_chunks,
                    metadata=record.metadata,
                )
            )

        # Sort by score descending, then by chunk_id for deterministic tie-breaking
        results.sort(key=lambda r: (-r.score, r.chunk_id))

        return results[:top_k]

    def delete(
        self,
        chunk_ids: Optional[List[str]] = None,
        document_id: Optional[str] = None,
        source_url: Optional[str] = None,
    ) -> int:
        """Delete vector records.

        Args:
            chunk_ids: Optional list of chunk IDs to delete.
            document_id: Optional document ID to delete.
            source_url: Optional source URL to delete.

        Returns:
            Number of records deleted.
        """
        if not chunk_ids and not document_id and not source_url:
            return 0

        to_delete = set()

        if chunk_ids:
            to_delete.update(chunk_ids)

        if document_id or source_url:
            for chunk_id, record in self._vectors.items():
                if document_id and record.document_id == document_id:
                    to_delete.add(chunk_id)
                if source_url and record.source_url == source_url:
                    to_delete.add(chunk_id)

        count = 0
        for chunk_id in to_delete:
            if chunk_id in self._vectors:
                del self._vectors[chunk_id]
                count += 1

        return count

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
        if not document_id and not source_url:
            return len(self._vectors)

        count = 0
        for record in self._vectors.values():
            if document_id and record.document_id != document_id:
                continue
            if source_url and record.source_url != source_url:
                continue
            count += 1

        return count

    def is_available(self) -> bool:
        """Always available."""
        return True

    def clear(self) -> int:
        """Clear all vectors.

        Returns:
            Number of records deleted.
        """
        count = len(self._vectors)
        self._vectors.clear()
        return count
