"""Pinecone vector store provider.

Provides a production-ready Pinecone implementation of the VectorStore
abstraction. Requires explicit configuration — never auto-creates indexes
or assumes embedding dimensions.

All provenance fields (chunk_id, document_id, source_url, page_number,
section, chunk_index, total_chunks, metadata) are preserved in Pinecone
metadata as JSON-safe values.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from app.services.vector.base import (
    VectorStore,
    VectorStoreNotAvailableError,
    VectorStoreOperationError,
)
from app.services.vector.config import VectorStoreConfig
from app.services.vector.models import SearchResult, VectorRecord

logger = logging.getLogger(__name__)

# Maximum metadata value length for Pinecone (50KB total per vector).
_MAX_METADATA_VALUE_LEN = 10000

# Maximum vectors per upsert request.
_UPSERT_BATCH_SIZE = 100


class PineconeConfigurationError(RuntimeError):
    """Raised when Pinecone configuration is missing or invalid."""


class PineconeVectorStore(VectorStore):
    """Pinecone vector store provider.

    Requires explicit configuration via VectorStoreConfig:
        - api_key: Pinecone API key (required)
        - url: Pinecone index host URL (required)
        - collection: Pinecone index name (required)
        - dimension: Vector dimension (required, must be positive)
        - timeout: Request timeout in seconds (default: 30)

    This provider does NOT:
        - Create Pinecone indexes automatically
        - Assume embedding dimensions
        - Fabricate embeddings
        - Silently fall back to in-memory storage

    Attributes:
        _config: The validated configuration.
        _index: The Pinecone Index instance (or None if unavailable).
    """

    def __init__(self, config: VectorStoreConfig) -> None:
        """Initialize Pinecone vector store from configuration.

        Args:
            config: Validated vector store configuration.

        Raises:
            PineconeConfigurationError: If required config is missing/invalid.
        """
        if not config.api_key:
            raise PineconeConfigurationError(
                "VECTOR_STORE_API_KEY is required for Pinecone provider. "
                "Set it in your environment or .env file."
            )
        if not config.url:
            raise PineconeConfigurationError(
                "VECTOR_STORE_URL is required for Pinecone provider. "
                "Set it to your Pinecone index host URL."
            )
        if not config.collection:
            raise PineconeConfigurationError(
                "VECTOR_STORE_COLLECTION is required for Pinecone provider. "
                "Set it to your Pinecone index name."
            )
        if config.dimension < 1:
            raise PineconeConfigurationError(
                f"VECTOR_STORE_DIMENSION must be >= 1, got {config.dimension}. "
                "Set it to match your embedding model output dimension."
            )

        self._config = config
        self._index: Any = None
        self._available: Optional[bool] = None

    def _connect(self) -> None:
        """Connect to Pinecone index (lazy initialization).

        Does NOT create the index — only connects to an existing one.
        """
        if self._index is not None:
            return

        try:
            from pinecone import Pinecone, ServerlessSpec
        except ImportError as exc:
            raise PineconeConfigurationError(
                "pinecone-client is not installed. "
                "Install it with: pip install pinecone-client"
            ) from exc

        try:
            pc = Pinecone(api_key=self._config.api_key)
            self._index = pc.Index(self._config.collection)
        except Exception as exc:
            self._available = False
            raise PineconeOperationError(
                f"Failed to connect to Pinecone index '{self._config.collection}': {exc}"
            ) from exc

    def _pinesafe_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Convert metadata to Pinecone-safe format.

        Pinecone metadata values must be strings, numbers, booleans,
        or lists of strings. Complex types are JSON-serialized.

        Args:
            metadata: Original metadata dict.

        Returns:
            Pinecone-safe metadata dict.
        """
        safe: Dict[str, Any] = {}
        for key, value in metadata.items():
            if isinstance(value, (str, int, float, bool)):
                safe[key] = value
            elif isinstance(value, list) and all(isinstance(v, str) for v in value):
                safe[key] = value
            else:
                # Serialize complex types as JSON strings, truncating if needed
                serialized = json.dumps(value, default=str)
                if len(serialized) > _MAX_METADATA_VALUE_LEN:
                    serialized = serialized[:_MAX_METADATA_VALUE_LEN]
                safe[key] = serialized
        return safe

    def _validate_dimension(self, records: List[VectorRecord]) -> None:
        """Validate that record embeddings match the configured dimension.

        Args:
            records: Vector records to validate.

        Raises:
            PineconeConfigurationError: If any embedding has wrong dimension.
        """
        for record in records:
            if len(record.embedding) != self._config.dimension:
                raise PineconeConfigurationError(
                    f"Embedding dimension mismatch for chunk_id={record.chunk_id}: "
                    f"expected {self._config.dimension}, got {len(record.embedding)}. "
                    "Ensure your embedding model output dimension matches "
                    "VECTOR_STORE_DIMENSION."
                )

    def upsert(self, records: List[VectorRecord]) -> int:
        """Insert or update vector records in Pinecone.

        Does NOT create the index. Batches requests in groups of 100.

        Args:
            records: List of vector records to upsert.

        Returns:
            Number of records successfully upserted.

        Raises:
            PineconeConfigurationError: If dimension mismatches.
            PineconeOperationError: If Pinecone operations fail.
        """
        if not records:
            return 0

        self._connect()
        self._validate_dimension(records)

        upserted = 0
        for i in range(0, len(records), _UPSERT_BATCH_SIZE):
            batch = records[i : i + _UPSERT_BATCH_SIZE]
            vectors = []
            for record in batch:
                metadata = {
                    "chunk_id": record.chunk_id,
                    "document_id": record.document_id,
                    "source_url": record.source_url,
                    "text": record.text[:_MAX_METADATA_VALUE_LEN],
                    "page_number": record.page_number,
                    "section": record.section,
                    "chunk_index": record.chunk_index,
                    "total_chunks": record.total_chunks,
                }
                if record.metadata:
                    metadata.update(self._pinesafe_metadata(record.metadata))
                vectors.append(
                    {
                        "id": record.chunk_id,
                        "values": record.embedding,
                        "metadata": metadata,
                    }
                )
            try:
                self._index.upsert(vectors=vectors)
                upserted += len(batch)
            except Exception as exc:
                raise PineconeOperationError(
                    f"Pinecone upsert failed for batch starting at index {i}: {exc}"
                ) from exc

        return upserted

    def search(
        self,
        embedding: List[float],
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search for similar vectors in Pinecone.

        Args:
            embedding: Query embedding vector.
            top_k: Number of results to return.
            filters: Optional metadata filters.

        Returns:
            List of search results ordered by score descending.

        Raises:
            PineconeOperationError: If Pinecone operations fail.
        """
        self._connect()

        # Convert filters to Pinecone metadata filter format
        pinecone_filter = None
        if filters:
            pinecone_filter = {}
            for key, value in filters.items():
                if isinstance(value, (str, int, float, bool)):
                    pinecone_filter[key] = {"$eq": value}

        try:
            response = self._index.query(
                vector=embedding,
                top_k=top_k,
                include_metadata=True,
                filter=pinecone_filter or None,
            )
        except Exception as exc:
            raise PineconeOperationError(
                f"Pinecone search failed: {exc}"
            ) from exc

        results: List[SearchResult] = []
        for match in response.get("matches", []):
            metadata = match.get("metadata", {})
            results.append(
                SearchResult(
                    chunk_id=metadata.get("chunk_id", match.get("id", "")),
                    document_id=metadata.get("document_id", ""),
                    source_url=metadata.get("source_url", ""),
                    text=metadata.get("text", ""),
                    score=float(match.get("score", 0.0)),
                    page_number=int(metadata.get("page_number", 1)),
                    section=metadata.get("section", ""),
                    chunk_index=int(metadata.get("chunk_index", 0)),
                    total_chunks=int(metadata.get("total_chunks", 1)),
                    metadata={
                        k: v
                        for k, v in metadata.items()
                        if k
                        not in {
                            "chunk_id",
                            "document_id",
                            "source_url",
                            "text",
                            "page_number",
                            "section",
                            "chunk_index",
                            "total_chunks",
                        }
                    },
                )
            )

        # Sort by score descending, then by chunk_id for deterministic tie-breaking
        results.sort(key=lambda r: (-r.score, r.chunk_id))
        return results

    def delete(
        self,
        chunk_ids: Optional[List[str]] = None,
        document_id: Optional[str] = None,
        source_url: Optional[str] = None,
    ) -> int:
        """Delete vector records from Pinecone.

        At least one filter must be provided. When using document_id or
        source_url, first queries for matching IDs, then deletes them.

        Args:
            chunk_ids: Optional list of chunk IDs to delete.
            document_id: Optional document ID to delete all chunks for.
            source_url: Optional source URL to delete all chunks for.

        Returns:
            Number of records deleted.

        Raises:
            PineconeOperationError: If Pinecone operations fail.
        """
        if not chunk_ids and not document_id and not source_url:
            return 0

        self._connect()

        if chunk_ids:
            try:
                self._index.delete(ids=chunk_ids)
                return len(chunk_ids)
            except Exception as exc:
                raise PineconeOperationError(
                    f"Pinecone delete by IDs failed: {exc}"
                ) from exc

        # For document_id or source_url, first query for matching IDs
        filter_dict: Dict[str, Any] = {}
        if document_id:
            filter_dict["document_id"] = {"$eq": document_id}
        if source_url:
            filter_dict["source_url"] = {"$eq": source_url}

        try:
            # Query with a high top_k to get all matching IDs
            response = self._index.query(
                vector=[0.0] * self._config.dimension,
                top_k=10000,
                include_metadata=False,
                filter=filter_dict,
            )
            ids_to_delete = [match["id"] for match in response.get("matches", [])]
            if ids_to_delete:
                self._index.delete(ids=ids_to_delete)
            return len(ids_to_delete)
        except Exception as exc:
            raise PineconeOperationError(
                f"Pinecone delete by filter failed: {exc}"
            ) from exc

    def count(
        self,
        document_id: Optional[str] = None,
        source_url: Optional[str] = None,
    ) -> int:
        """Count vectors in Pinecone matching optional filters.

        Uses the describe_index_stats endpoint when no filters are provided.
        For filtered counts, queries with a high top_k and counts matches.

        Args:
            document_id: Optional filter by document ID.
            source_url: Optional filter by source URL.

        Returns:
            Number of vectors matching the filter.
        """
        self._connect()

        if not document_id and not source_url:
            try:
                stats = self._index.describe_index_stats()
                return stats.get("total_vector_count", 0)
            except Exception as exc:
                raise PineconeOperationError(
                    f"Pinecone describe_index_stats failed: {exc}"
                ) from exc

        # Filtered count — query with a high top_k
        filter_dict: Dict[str, Any] = {}
        if document_id:
            filter_dict["document_id"] = {"$eq": document_id}
        if source_url:
            filter_dict["source_url"] = {"$eq": source_url}

        try:
            response = self._index.query(
                vector=[0.0] * self._config.dimension,
                top_k=10000,
                include_metadata=False,
                filter=filter_dict,
            )
            return len(response.get("matches", []))
        except Exception as exc:
            raise PineconeOperationError(
                f"Pinecone count query failed: {exc}"
            ) from exc

    def is_available(self) -> bool:
        """Check if the Pinecone vector store is available.

        Returns:
            True if the Pinecone index is connected and accessible.
        """
        if self._available is False:
            return False
        try:
            self._connect()
            self._index.describe_index_stats()
            self._available = True
            return True
        except Exception:
            self._available = False
            return False

    def clear(self) -> int:
        """Clear all vectors from the Pinecone index.

        Uses delete with no filter to remove all vectors.

        Returns:
            1 on success (Pinecone does not return exact count for delete-all).

        Raises:
            PineconeOperationError: If Pinecone operations fail.
        """
        self._connect()
        try:
            self._index.delete(delete_all=True)
            return 1
        except Exception as exc:
            raise PineconeOperationError(
                f"Pinecone clear failed: {exc}"
            ) from exc


class PineconeOperationError(VectorStoreOperationError):
    """Raised when a Pinecone operation fails."""
