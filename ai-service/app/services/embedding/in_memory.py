"""In-memory embedding service for testing.

Provides a deterministic embedding service that does not require
any external dependencies. Used for unit tests and development.
"""
from __future__ import annotations

import hashlib
import struct
from typing import List, Optional

from app.services.embedding.base import EmbeddingService
from app.services.embedding.models import EmbeddingRecord, EmbeddingResult


class InMemoryEmbeddingService(EmbeddingService):
    """In-memory embedding service.

    Generates deterministic pseudo-embeddings using SHA-256 hashing.
    Not suitable for production use — designed for testing only.
    """

    def __init__(self, dimension: int = 768, model: str = "in_memory") -> None:
        """Initialize in-memory embedding service.

        Args:
            dimension: Embedding dimension.
            model: Model name to report.
        """
        self._dimension = dimension
        self._model = model

    def _text_to_embedding(self, text: str) -> List[float]:
        """Generate a deterministic pseudo-embedding from text.

        Uses SHA-256 hashing to create a deterministic vector.
        The vector is normalized to unit length.

        Args:
            text: Input text.

        Returns:
            List of floats representing the embedding.
        """
        # Generate deterministic hash
        text_bytes = text.encode("utf-8")
        hash_bytes = hashlib.sha256(text_bytes).digest()

        # Expand hash to fill dimension using repeated hashing
        embedding_bytes = b""
        counter = 0
        while len(embedding_bytes) < self._dimension * 4:  # 4 bytes per float
            counter_bytes = struct.pack("<I", counter)
            chunk = hashlib.sha256(hash_bytes + counter_bytes).digest()
            embedding_bytes += chunk
            counter += 1

        # Convert bytes to floats
        embedding = []
        for i in range(self._dimension):
            byte_val = embedding_bytes[i * 4 : (i + 1) * 4]
            # Convert to float in [-1, 1] range
            int_val = struct.unpack("<I", byte_val)[0]
            float_val = (int_val / 0xFFFFFFFF) * 2 - 1
            embedding.append(float_val)

        # Normalize to unit length
        norm = sum(x * x for x in embedding) ** 0.5
        if norm > 0:
            embedding = [x / norm for x in embedding]

        return embedding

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
            document_id: Document identifier.
            source_url: Source URL.
            chunk_id: Chunk identifier.
            metadata: Additional metadata.

        Returns:
            EmbeddingRecord with deterministic embedding.
        """
        if not text.strip():
            return EmbeddingRecord(
                chunk_id=chunk_id or "empty",
                document_id=document_id,
                source_url=source_url,
                text=text,
                embedding=[0.0] * self._dimension,
                metadata=metadata or {},
            )

        embedding = self._text_to_embedding(text)

        return EmbeddingRecord(
            chunk_id=chunk_id or hashlib.sha256(text.encode()).hexdigest()[:16],
            document_id=document_id,
            source_url=source_url,
            text=text,
            embedding=embedding,
            metadata=metadata or {},
        )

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
            document_id: Document identifier.
            source_url: Source URL.
            chunk_ids: Optional list of chunk identifiers.
            metadata: Additional metadata.

        Returns:
            EmbeddingResult with all embedding records.
        """
        if not texts:
            return EmbeddingResult(
                model=self._model,
                dimension=self._dimension,
                total_chunks=0,
            )

        ids = chunk_ids or [None] * len(texts)
        records = []

        for i, text in enumerate(texts):
            chunk_id = ids[i] if i < len(ids) else None
            record = self.embed_text(
                text=text,
                document_id=document_id,
                source_url=source_url,
                chunk_id=chunk_id or "",
                metadata=metadata,
            )
            records.append(record)

        return EmbeddingResult(
            records=records,
            model=self._model,
            dimension=self._dimension,
            total_chunks=len(texts),
            failed_chunks=0,
        )

    def get_dimension(self) -> int:
        """Return the embedding dimension."""
        return self._dimension

    def get_model_name(self) -> str:
        """Return the model name."""
        return self._model

    def is_available(self) -> bool:
        """Always available."""
        return True
