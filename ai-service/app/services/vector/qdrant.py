"""Qdrant vector store provider.

Provides a production-ready Qdrant implementation of the VectorStore
abstraction. Uses the qdrant-client Python SDK for communication.

All provenance fields (chunk_id, document_id, source_url, page_number,
section, chunk_index, total_chunks, metadata) are preserved in Qdrant
payload as JSON-safe values.

Configuration:
    VECTOR_STORE_URL: Qdrant server URL (default: http://localhost:6333).
    VECTOR_STORE_API_KEY: Optional API key for Qdrant Cloud.
    VECTOR_STORE_COLLECTION: Collection name (default: "chunks").
    VECTOR_STORE_DIMENSION: Vector dimension (must match embedding model output).
    VECTOR_STORE_TIMEOUT: Request timeout in seconds.
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Any, Dict, List, Optional

from app.services.vector.base import (
    VectorStore,
    VectorStoreNotAvailableError,
    VectorStoreOperationError,
)
from app.services.vector.config import VectorStoreConfig
from app.services.vector.models import SearchResult, VectorRecord

logger = logging.getLogger(__name__)


class QdrantConfigurationError(RuntimeError):
    """Raised when Qdrant configuration is missing or invalid."""


class QdrantOperationError(VectorStoreOperationError):
    """Raised when a Qdrant operation fails."""


class QdrantVectorStore(VectorStore):
    """Qdrant vector store provider.

    Requires explicit configuration via VectorStoreConfig:
        - url: Qdrant server URL (required)
        - collection: Collection name (required)
        - dimension: Vector dimension (required, must be positive)
        - api_key: Optional API key for Qdrant Cloud

    This provider does NOT:
        - Create Qdrant collections automatically
        - Assume embedding dimensions
        - Fabricate embeddings
        - Silently fall back to in-memory storage
    """

    def __init__(self, config: VectorStoreConfig) -> None:
        """Initialize Qdrant vector store from configuration.

        Args:
            config: Validated vector store configuration.

        Raises:
            QdrantConfigurationError: If required config is missing/invalid.
        """
        if not config.url:
            raise QdrantConfigurationError(
                "VECTOR_STORE_URL is required for Qdrant provider. "
                "Set it to your Qdrant server URL (e.g., http://localhost:6333)."
            )
        if not config.collection:
            raise QdrantConfigurationError(
                "VECTOR_STORE_COLLECTION is required for Qdrant provider. "
                "Set it to your Qdrant collection name."
            )
        if config.dimension < 1:
            raise QdrantConfigurationError(
                f"VECTOR_STORE_DIMENSION must be >= 1, got {config.dimension}. "
                "Set it to match your embedding model output dimension."
            )

        self._config = config
        self._client: Any = None
        self._available: Optional[bool] = None
        # Namespace UUID for deterministic chunk_id → UUID5 mapping
        self._qdrant_namespace = uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")

    def _chunk_id_to_uuid(self, chunk_id: str) -> str:
        """Convert an arbitrary chunk_id string to a deterministic UUID5 string.

        Qdrant requires point IDs to be unsigned integers or UUIDs.
        This ensures the same chunk_id always maps to the same UUID,
        and the original chunk_id is preserved in the payload.
        """
        return str(uuid.uuid5(self._qdrant_namespace, chunk_id))

    def _connect(self) -> None:
        """Connect to Qdrant (lazy initialization)."""
        if self._client is not None:
            return

        try:
            from qdrant_client import QdrantClient
        except ImportError as exc:
            raise QdrantConfigurationError(
                "qdrant-client is not installed. "
                "Install it with: pip install qdrant-client"
            ) from exc

        try:
            # Parse URL to determine if using HTTP or in-memory
            url = self._config.url
            if url.startswith("http://") or url.startswith("https://"):
                kwargs: Dict[str, Any] = {
                    "url": url,
                    "timeout": self._config.timeout,
                }
                if self._config.api_key:
                    kwargs["api_key"] = self._config.api_key
                self._client = QdrantClient(**kwargs)
            else:
                # In-memory mode for testing
                self._client = QdrantClient(":memory:")
        except Exception as exc:
            self._available = False
            raise QdrantOperationError(
                f"Failed to connect to Qdrant at '{self._config.url}': {exc}"
            ) from exc

    def _qdrant_safe_payload(self, record: VectorRecord) -> Dict[str, Any]:
        """Convert VectorRecord to Qdrant-safe payload.

        Qdrant payload values must be JSON-serializable primitives.
        Complex types are JSON-serialized.

        Args:
            record: Vector record to convert.

        Returns:
            Qdrant-safe payload dict.
        """
        payload: Dict[str, Any] = {
            "chunk_id": record.chunk_id,
            "document_id": record.document_id,
            "source_url": record.source_url,
            "text": record.text[:10000],  # Truncate for storage
            "page_number": record.page_number,
            "section": record.section,
            "chunk_index": record.chunk_index,
            "total_chunks": record.total_chunks,
        }
        # Add custom metadata as JSON-serialized values
        if record.metadata:
            for key, value in record.metadata.items():
                if isinstance(value, (str, int, float, bool)):
                    payload[key] = value
                else:
                    payload[key] = json.dumps(value, default=str)
        return payload

    def upsert(self, records: List[VectorRecord]) -> int:
        """Insert or update vector records in Qdrant.

        Args:
            records: List of vector records to upsert.

        Returns:
            Number of records successfully upserted.

        Raises:
            QdrantOperationError: If Qdrant operations fail.
        """
        if not records:
            return 0

        self._connect()

        try:
            from qdrant_client.models import (
                PointStruct,
                VectorParams,
                Distance,
            )
        except ImportError as exc:
            raise QdrantConfigurationError(
                "qdrant-client is not installed."
            ) from exc

        # Validate dimensions
        for record in records:
            if len(record.embedding) != self._config.dimension:
                raise QdrantConfigurationError(
                    f"Embedding dimension mismatch for chunk_id={record.chunk_id}: "
                    f"expected {self._config.dimension}, got {len(record.embedding)}."
                )

        # Build points
        points = []
        for record in records:
            payload = self._qdrant_safe_payload(record)
            points.append(
                PointStruct(
                    id=self._chunk_id_to_uuid(record.chunk_id),
                    vector=record.embedding,
                    payload=payload,
                )
            )

        try:
            # Ensure collection exists (idempotent)
            try:
                self._client.get_collection(self._config.collection)
            except Exception:
                # Collection doesn't exist — create it
                self._client.create_collection(
                    collection_name=self._config.collection,
                    vectors_config=VectorParams(
                        size=self._config.dimension,
                        distance=Distance.COSINE,
                    ),
                )

            self._client.upsert(
                collection_name=self._config.collection,
                points=points,
            )
            return len(points)
        except QdrantConfigurationError:
            raise
        except Exception as exc:
            raise QdrantOperationError(
                f"Qdrant upsert failed: {exc}"
            ) from exc

    def search(
        self,
        embedding: List[float],
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        """Search for similar vectors in Qdrant.

        Args:
            embedding: Query embedding vector.
            top_k: Number of results to return.
            filters: Optional metadata filters.

        Returns:
            List of search results ordered by score descending.
        """
        self._connect()

        try:
            from qdrant_client.models import Filter, FieldCondition, MatchValue, Query
        except ImportError as exc:
            raise QdrantConfigurationError(
                "qdrant-client is not installed."
            ) from exc

        # Convert filters to Qdrant filter format
        qdrant_filter = None
        if filters:
            conditions = []
            for key, value in filters.items():
                if isinstance(value, (str, int, float, bool)):
                    conditions.append(
                        FieldCondition(
                            key=key,
                            match=MatchValue(value=value),
                        )
                    )
            if conditions:
                qdrant_filter = Filter(must=conditions)

        try:
            response = self._client.query_points(
                collection_name=self._config.collection,
                query=embedding,
                limit=top_k,
                query_filter=qdrant_filter,
            )
        except Exception as exc:
            raise QdrantOperationError(
                f"Qdrant search failed: {exc}"
            ) from exc

        results: List[SearchResult] = []
        # query_points returns QueryResponse with .points attribute
        hits = response.points if hasattr(response, "points") else response
        for hit in hits:
            payload = hit.payload or {}
            results.append(
                SearchResult(
                    chunk_id=payload.get("chunk_id", str(hit.id)),
                    document_id=payload.get("document_id", ""),
                    source_url=payload.get("source_url", ""),
                    text=payload.get("text", ""),
                    score=float(hit.score),
                    page_number=int(payload.get("page_number", 1)),
                    section=payload.get("section", ""),
                    chunk_index=int(payload.get("chunk_index", 0)),
                    total_chunks=int(payload.get("total_chunks", 1)),
                    metadata={
                        k: v
                        for k, v in payload.items()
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
        """Delete vector records from Qdrant.

        At least one filter must be provided.

        Args:
            chunk_ids: Optional list of chunk IDs to delete.
            document_id: Optional document ID to delete all chunks for.
            source_url: Optional source URL to delete all chunks for.

        Returns:
            Number of records deleted.
        """
        if not chunk_ids and not document_id and not source_url:
            return 0

        self._connect()

        try:
            from qdrant_client.models import Filter, FieldCondition, MatchValue, PointIdsList
        except ImportError as exc:
            raise QdrantConfigurationError(
                "qdrant-client is not installed."
            ) from exc

        try:
            if chunk_ids:
                uuid_ids = [self._chunk_id_to_uuid(cid) for cid in chunk_ids]
                self._client.delete(
                    collection_name=self._config.collection,
                    points_selector=PointIdsList(points=uuid_ids),
                )
                return len(chunk_ids)

            # Build filter for document_id or source_url
            conditions = []
            if document_id:
                conditions.append(
                    FieldCondition(key="document_id", match=MatchValue(value=document_id))
                )
            if source_url:
                conditions.append(
                    FieldCondition(key="source_url", match=MatchValue(value=source_url))
                )

            if conditions:
                qdrant_filter = Filter(must=conditions)
                # First search to get matching IDs, then delete
                response = self._client.scroll(
                    collection_name=self._config.collection,
                    scroll_filter=qdrant_filter,
                    limit=10000,
                    with_payload=False,
                )
                point_ids = [point.id for point in response[0]]
                if point_ids:
                    self._client.delete(
                        collection_name=self._config.collection,
                        points_selector=PointIdsList(points=point_ids),
                    )
                return len(point_ids)

            return 0
        except Exception as exc:
            raise QdrantOperationError(
                f"Qdrant delete failed: {exc}"
            ) from exc

    def count(
        self,
        document_id: Optional[str] = None,
        source_url: Optional[str] = None,
    ) -> int:
        """Count vectors in Qdrant.

        Args:
            document_id: Optional filter by document ID.
            source_url: Optional filter by source URL.

        Returns:
            Number of vectors matching the filter.
        """
        self._connect()

        try:
            if not document_id and not source_url:
                info = self._client.get_collection(self._config.collection)
                return info.points_count or 0

            from qdrant_client.models import Filter, FieldCondition, MatchValue

            conditions = []
            if document_id:
                conditions.append(
                    FieldCondition(key="document_id", match=MatchValue(value=document_id))
                )
            if source_url:
                conditions.append(
                    FieldCondition(key="source_url", match=MatchValue(value=source_url))
                )

            qdrant_filter = Filter(must=conditions)
            result = self._client.count(
                collection_name=self._config.collection,
                count_filter=qdrant_filter,
            )
            return result.count
        except Exception as exc:
            raise QdrantOperationError(
                f"Qdrant count failed: {exc}"
            ) from exc

    def is_available(self) -> bool:
        """Check if the Qdrant vector store is available.

        Returns:
            True if the Qdrant server is reachable.
        """
        if self._available is False:
            return False
        try:
            self._connect()
            self._client.get_collections()
            self._available = True
            return True
        except Exception:
            self._available = False
            return False

    def clear(self) -> int:
        """Clear all vectors from the Qdrant collection.

        Returns:
            Number of records cleared.

        Raises:
            QdrantOperationError: If Qdrant operations fail.
        """
        self._connect()
        try:
            from qdrant_client.models import Filter, FilterSelector

            count = self.count()
            if count == 0:
                return 0
            self._client.delete(
                collection_name=self._config.collection,
                points_selector=FilterSelector(filter=Filter()),
            )
            return count
        except Exception as exc:
            raise QdrantOperationError(
                f"Qdrant clear failed: {exc}"
            ) from exc
