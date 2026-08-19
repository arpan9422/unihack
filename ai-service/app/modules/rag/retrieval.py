"""RAG retrieval service.

Provides semantic retrieval by combining embedding and vector store
operations. Given a query and optional context, retrieves relevant
chunks with full provenance.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.modules.rag.config import RAGConfig, get_rag_config
from app.services.embedding.base import EmbeddingService
from app.services.vector.base import VectorStore
from app.services.vector.models import RetrievalResult

logger = logging.getLogger(__name__)


class RAGRetrievalService:
    """RAG retrieval service.

    Combines embedding service and vector store for semantic retrieval.
    """

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        config: Optional[RAGConfig] = None,
    ) -> None:
        """Initialize RAG retrieval service.

        Args:
            embedding_service: Embedding service for query embedding.
            vector_store: Vector store for similarity search.
            config: Optional RAG configuration.
        """
        self._embedding = embedding_service
        self._vector_store = vector_store
        self._config = config or get_rag_config()

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        filters: Optional[Dict[str, Any]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> RetrievalResult:
        """Retrieve relevant chunks for a query.

        Args:
            query: Query text.
            top_k: Number of results to return.
            filters: Optional filters (document_id, source_url, etc.).
            context: Optional context (product info, etc.) for future use.

        Returns:
            RetrievalResult with search results and provenance.

        Raises:
            Nothing — empty retrieval is a valid result.
        """
        if not query or not query.strip():
            return RetrievalResult(
                query=query,
                top_k=top_k or self._config.default_top_k,
                model=self._embedding.get_model_name(),
                dimension=self._embedding.get_dimension(),
                filters=filters or {},
            )

        # Clamp top_k
        k = top_k or self._config.default_top_k
        k = min(k, self._config.max_top_k)

        # Embed the query
        try:
            query_record = self._embedding.embed_text(
                text=query,
                document_id="",
                source_url="",
                chunk_id="query",
            )
        except Exception as exc:
            logger.warning("Query embedding failed: %s", exc)
            return RetrievalResult(
                query=query,
                top_k=k,
                model=self._embedding.get_model_name(),
                dimension=self._embedding.get_dimension(),
                filters=filters or {},
                metadata={"error": str(exc)},
            )

        # Search vector store
        try:
            results = self._vector_store.search(
                embedding=query_record.embedding,
                top_k=k,
                filters=filters,
            )
        except Exception as exc:
            logger.warning("Vector search failed: %s", exc)
            return RetrievalResult(
                query=query,
                top_k=k,
                model=self._embedding.get_model_name(),
                dimension=self._embedding.get_dimension(),
                filters=filters or {},
                metadata={"error": str(exc)},
            )

        # Filter by minimum score
        if self._config.min_score > 0:
            results = [r for r in results if r.score >= self._config.min_score]

        # Truncate text if configured
        if self._config.text_truncation_length > 0 and self._config.include_text:
            for r in results:
                if len(r.text) > self._config.text_truncation_length:
                    # Create a new result with truncated text
                    r = r.model_copy(
                        update={"text": r.text[: self._config.text_truncation_length]}
                    )

        # Build result
        return RetrievalResult(
            query=query,
            results=results,
            top_k=k,
            total_results=len(results),
            model=self._embedding.get_model_name(),
            dimension=self._embedding.get_dimension(),
            filters=filters or {},
        )

    def index_chunks(
        self,
        chunks: List[Dict[str, Any]],
    ) -> int:
        """Index chunks into the vector store.

        Args:
            chunks: List of chunk dicts with at minimum:
                - chunk_id: str
                - document_id: str
                - source_url: str
                - text: str
                - page_number: int (optional)
                - section: str (optional)
                - chunk_index: int (optional)
                - total_chunks: int (optional)
                - metadata: dict (optional)

        Returns:
            Number of chunks successfully indexed.
        """
        if not chunks:
            return 0

        texts = [c.get("text", "") for c in chunks]
        chunk_ids = [c.get("chunk_id", "") for c in chunks]

        # Embed all texts
        result = self._embedding.embed_texts(
            texts=texts,
            document_id=chunks[0].get("document_id", "") if chunks else "",
            source_url=chunks[0].get("source_url", "") if chunks else "",
            chunk_ids=chunk_ids,
        )

        if not result.records:
            return 0

        # Build vector records
        from app.services.vector.models import VectorRecord

        vector_records = []
        for i, record in enumerate(result.records):
            chunk = chunks[i] if i < len(chunks) else {}
            vector_records.append(
                VectorRecord(
                    chunk_id=record.chunk_id,
                    document_id=record.document_id,
                    source_url=record.source_url,
                    embedding=record.embedding,
                    text=record.text[:500],  # Truncate for storage
                    page_number=chunk.get("page_number", 1),
                    section=chunk.get("section", ""),
                    chunk_index=chunk.get("chunk_index", 0),
                    total_chunks=chunk.get("total_chunks", 1),
                    metadata=chunk.get("metadata", {}),
                )
            )

        # Upsert into vector store
        return self._vector_store.upsert(vector_records)

    def is_available(self) -> bool:
        """Check if the RAG service is available.

        Returns:
            True if both embedding and vector store are available.
        """
        return self._embedding.is_available() and self._vector_store.is_available()
