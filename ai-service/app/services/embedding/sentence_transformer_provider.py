"""Sentence Transformers embedding provider.

Uses the ``sentence-transformers`` library to generate text embeddings
entirely locally — no API keys, no network calls after model download.

The model is loaded lazily on first use. The embedding dimension is
determined from the actual loaded model, not from configuration.

Environment variables:
    EMBEDDING_MODEL: Model name (default: "BAAI/bge-base-en-v1.5").
    EMBEDDING_DIMENSION: Expected dimension (validated against model).
    EMBEDDING_DEVICE: Device override ("cpu", "cuda", "mps", or None for auto).
"""
from __future__ import annotations

import logging
from typing import List, Optional

from app.services.embedding.base import (
    EmbeddingService,
    EmbeddingError,
    EmbeddingFailedError,
    EmbeddingNotAvailableError,
)
from app.services.embedding.models import EmbeddingRecord, EmbeddingResult

logger = logging.getLogger(__name__)


class SentenceTransformerEmbeddingService(EmbeddingService):
    """Sentence Transformers embedding provider.

    Runs embedding models locally via PyTorch. No API keys required.
    The model is loaded lazily on first embedding call.
    """

    def __init__(
        self,
        *,
        model: str = "BAAI/bge-base-en-v1.5",
        dimension: int = 768,
        device: Optional[str] = None,
    ) -> None:
        """Initialize Sentence Transformer embedding service.

        Args:
            model: HuggingFace model name or path.
            dimension: Expected embedding dimension (validated at runtime).
            device: Device to use ("cpu", "cuda", "mps", or None for auto).
        """
        self._model_name = model
        self._configured_dimension = dimension
        self._device = device
        self._model = None  # Lazy load
        self._actual_dimension: Optional[int] = None

    def _load_model(self) -> None:
        """Load the sentence-transformers model lazily.

        Downloads from HuggingFace on first use if not cached.
        """
        if self._model is not None:
            return

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingNotAvailableError(
                "sentence-transformers is not installed. "
                "Install it with: pip install sentence-transformers"
            ) from exc

        try:
            logger.info("Loading embedding model: %s", self._model_name)
            self._model = SentenceTransformer(self._model_name, device=self._device)
            # Determine actual dimension from the loaded model
            self._actual_dimension = self._model.get_embedding_dimension()
            logger.info(
                "Embedding model loaded: %s (dimension=%d)",
                self._model_name,
                self._actual_dimension,
            )
            # Validate configured dimension matches actual
            if self._configured_dimension != self._actual_dimension:
                raise EmbeddingFailedError(
                    f"Embedding dimension mismatch: configured={self._configured_dimension}, "
                    f"actual={self._actual_dimension}. "
                    f"Set EMBEDDING_DIMENSION={self._actual_dimension} to match the model."
                )
        except EmbeddingFailedError:
            raise
        except Exception as exc:
            raise EmbeddingFailedError(
                f"Failed to load embedding model '{self._model_name}': {exc}"
            ) from exc

    def is_available(self) -> bool:
        """Check if the embedding service is available.

        Returns True if sentence-transformers is importable.
        """
        try:
            import sentence_transformers  # noqa: F401
            return True
        except ImportError:
            return False

    def get_dimension(self) -> int:
        """Return the embedding dimension.

        Returns the actual model dimension if loaded, otherwise the
        configured dimension.
        """
        if self._actual_dimension is not None:
            return self._actual_dimension
        return self._configured_dimension

    def get_model_name(self) -> str:
        """Return the model name."""
        return self._model_name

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
            EmbeddingFailedError: If embedding fails.
        """
        if not text.strip():
            return EmbeddingRecord(
                chunk_id=chunk_id or "empty",
                document_id=document_id,
                source_url=source_url,
                text=text,
                embedding=[0.0] * self.get_dimension(),
                metadata=metadata or {},
            )

        self._load_model()

        try:
            embedding = self._model.encode(text, normalize_embeddings=True)
            embedding_list = embedding.tolist() if hasattr(embedding, "tolist") else list(embedding)
        except Exception as exc:
            raise EmbeddingFailedError(
                f"Sentence transformer embedding failed: {exc}"
            ) from exc

        return EmbeddingRecord(
            chunk_id=chunk_id or "",
            document_id=document_id,
            source_url=source_url,
            text=text,
            embedding=embedding_list,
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
            document_id: Document identifier for provenance.
            source_url: Source URL for provenance.
            chunk_ids: Optional list of chunk identifiers.
            metadata: Additional metadata.

        Returns:
            EmbeddingResult with all embedding records.
        """
        if not texts:
            return EmbeddingResult(
                model=self._model_name,
                dimension=self.get_dimension(),
                total_chunks=0,
            )

        self._load_model()

        try:
            embeddings = self._model.encode(texts, normalize_embeddings=True)
        except Exception as exc:
            return EmbeddingResult(
                model=self._model_name,
                dimension=self.get_dimension(),
                total_chunks=len(texts),
                failed_chunks=len(texts),
                errors=[f"Sentence transformer embedding failed: {exc}"],
            )

        ids = chunk_ids or [None] * len(texts)
        records = []
        failed = 0
        errors = []

        for i, text in enumerate(texts):
            emb = embeddings[i] if i < len(embeddings) else None
            chunk_id = ids[i] if i < len(ids) else None

            if emb is not None:
                records.append(
                    EmbeddingRecord(
                        chunk_id=chunk_id or "",
                        document_id=document_id,
                        source_url=source_url,
                        text=text,
                        embedding=emb.tolist() if hasattr(emb, "tolist") else list(emb),
                        metadata=metadata or {},
                    )
                )
            else:
                failed += 1
                errors.append(f"Missing embedding for chunk {i}")

        return EmbeddingResult(
            records=records,
            model=self._model_name,
            dimension=self.get_dimension(),
            total_chunks=len(texts),
            failed_chunks=failed,
            errors=errors,
        )
