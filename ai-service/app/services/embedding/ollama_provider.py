"""Ollama Cloud embedding provider.

Uses the official ``ollama`` Python client to communicate with
Ollama Cloud for text embedding generation. The provider is configured
through environment variables (``OLLAMA_API_KEY``, ``OLLAMA_BASE_URL``,
``EMBEDDING_MODEL``) — no secrets are hard-coded.

This provider supports:

- single text embedding
- batch text embedding
- configurable embedding model and dimension

Event loop lifecycle:

The ``ollama.AsyncClient`` binds to the event loop active when its
transport is first use. The provider handles this by lazily creating
the client on first use and recreating it when the enclosing event
loop changes (detected via ``RuntimeError: Event loop is closed``).
"""
from __future__ import annotations

import logging
from typing import List, Optional

import ollama

from app.services.embedding.base import EmbeddingService, EmbeddingError, EmbeddingFailedError, EmbeddingNotAvailableError
from app.services.embedding.models import EmbeddingRecord, EmbeddingResult

logger = logging.getLogger(__name__)


class OllamaEmbeddingService(EmbeddingService):
    """Ollama Cloud embedding provider.

    Uses the ollama Python client to generate text embeddings via
    the Ollama Cloud API.
    """

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://ollama.com",
        model: str = "nomic-embed-text",
        dimension: int = 768,
        timeout: int = 30,
    ) -> None:
        """Initialize Ollama embedding service.

        Args:
            api_key: Ollama API key.
            base_url: Ollama API base URL.
            model: Embedding model name.
            dimension: Expected embedding dimension.
            timeout: Request timeout in seconds.
        """
        self._api_key = api_key
        self._base_url = base_url
        self._model = model
        self._dimension = dimension
        self._timeout = timeout
        # Lazy client — created on first use, recreated on loop change
        self._client: Optional[ollama.AsyncClient] = None

    @classmethod
    def from_env(cls) -> "OllamaEmbeddingService":
        """Create service from environment variables.

        Uses OLLAMA_API_KEY, OLLAMA_BASE_URL, EMBEDDING_MODEL,
        EMBEDDING_DIMENSION, and EMBEDDING_TIMEOUT.

        Returns:
            OllamaEmbeddingService instance.
        """
        import os
        return cls(
            api_key=os.getenv("OLLAMA_API_KEY", ""),
            base_url=os.getenv("OLLAMA_BASE_URL", "https://ollama.com"),
            model=os.getenv("EMBEDDING_MODEL", "nomic-embed-text"),
            dimension=int(os.getenv("EMBEDDING_DIMENSION", "768")),
            timeout=int(os.getenv("EMBEDDING_TIMEOUT", "30")),
        )

    def _get_client(self) -> ollama.AsyncClient:
        """Return the AsyncClient, creating it lazily if needed."""
        if self._client is None:
            self._client = ollama.AsyncClient(
                host=self._base_url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=self._timeout,
            )
        return self._client

    def _reset_client(self) -> None:
        """Reset the client so it will be recreated on next use."""
        self._client = None

    def is_available(self) -> bool:
        """Check if the Ollama embedding service is available.

        Returns True if an API key is configured.
        """
        return bool(self._api_key)

    def get_dimension(self) -> int:
        """Return the embedding dimension."""
        return self._dimension

    def get_model_name(self) -> str:
        """Return the embedding model name."""
        return self._model

    def embed_text(
        self,
        text: str,
        document_id: str = "",
        source_url: str = "",
        chunk_id: str = "",
        metadata: Optional[dict] = None,
    ) -> EmbeddingRecord:
        """Embed a single text string (synchronous wrapper).

        This is a synchronous convenience method that runs the async
        embedding in a new event loop. Prefer embed_texts() for
        production use.
        """
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # We're inside an async context — use a new loop
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    result = pool.submit(
                        asyncio.run,
                        self._async_embed_single(text, document_id, source_url, chunk_id, metadata),
                    ).result()
                return result
            else:
                return loop.run_until_complete(
                    self._async_embed_single(text, document_id, source_url, chunk_id, metadata)
                )
        except RuntimeError:
            return asyncio.run(
                self._async_embed_single(text, document_id, source_url, chunk_id, metadata)
            )

    async def _async_embed_single(
        self,
        text: str,
        document_id: str = "",
        source_url: str = "",
        chunk_id: str = "",
        metadata: Optional[dict] = None,
    ) -> EmbeddingRecord:
        """Embed a single text string (async)."""
        if not text.strip():
            return EmbeddingRecord(
                chunk_id=chunk_id or "empty",
                document_id=document_id,
                source_url=source_url,
                text=text,
                embedding=[0.0] * self._dimension,
                metadata=metadata or {},
            )

        try:
            client = self._get_client()
            response = await client.embed(
                model=self._model,
                input=text,
            )
        except ollama.ResponseError as exc:
            raise EmbeddingFailedError(f"Ollama embedding API error: {exc}") from exc
        except RuntimeError as exc:
            if "Event loop is closed" in str(exc):
                logger.debug("Event loop closed, recreating AsyncClient for new loop")
                self._reset_client()
                client = self._get_client()
                response = await client.embed(
                    model=self._model,
                    input=text,
                )
            else:
                raise EmbeddingFailedError(f"Ollama embedding request failed: {exc}") from exc
        except Exception as exc:
            raise EmbeddingFailedError(f"Ollama embedding request failed: {exc}") from exc

        embeddings = response.embeddings
        if not embeddings or not embeddings[0]:
            return EmbeddingRecord(
                chunk_id=chunk_id or "",
                document_id=document_id,
                source_url=source_url,
                text=text,
                embedding=[0.0] * self._dimension,
                metadata=metadata or {},
            )

        embedding = list(embeddings[0])

        return EmbeddingRecord(
            chunk_id=chunk_id or "",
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
        """Embed multiple text strings (synchronous wrapper)."""
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    result = pool.submit(
                        asyncio.run,
                        self._async_embed_batch(texts, document_id, source_url, chunk_ids, metadata),
                    ).result()
                return result
            else:
                return loop.run_until_complete(
                    self._async_embed_batch(texts, document_id, source_url, chunk_ids, metadata)
                )
        except RuntimeError:
            return asyncio.run(
                self._async_embed_batch(texts, document_id, source_url, chunk_ids, metadata)
            )

    async def _async_embed_batch(
        self,
        texts: List[str],
        document_id: str = "",
        source_url: str = "",
        chunk_ids: Optional[List[str]] = None,
        metadata: Optional[dict] = None,
    ) -> EmbeddingResult:
        """Embed multiple text strings (async)."""
        if not texts:
            return EmbeddingResult(
                model=self._model,
                dimension=self._dimension,
                total_chunks=0,
            )

        try:
            client = self._get_client()
            response = await client.embed(
                model=self._model,
                input=texts,
            )
        except ollama.ResponseError as exc:
            return EmbeddingResult(
                model=self._model,
                dimension=self._dimension,
                total_chunks=len(texts),
                failed_chunks=len(texts),
                errors=[f"Ollama embedding API error: {exc}"],
            )
        except RuntimeError as exc:
            if "Event loop is closed" in str(exc):
                logger.debug("Event loop closed, recreating AsyncClient for new loop")
                self._reset_client()
                client = self._get_client()
                response = await client.embed(
                    model=self._model,
                    input=texts,
                )
            else:
                return EmbeddingResult(
                    model=self._model,
                    dimension=self._dimension,
                    total_chunks=len(texts),
                    failed_chunks=len(texts),
                    errors=[f"Ollama embedding request failed: {exc}"],
                )
        except Exception as exc:
            return EmbeddingResult(
                model=self._model,
                dimension=self._dimension,
                total_chunks=len(texts),
                failed_chunks=len(texts),
                errors=[f"Ollama embedding request failed: {exc}"],
            )

        embeddings_list = response.embeddings
        ids = chunk_ids or [None] * len(texts)
        records = []
        failed = 0
        errors = []

        for i, text in enumerate(texts):
            emb = embeddings_list[i] if i < len(embeddings_list) else None
            chunk_id = ids[i] if i < len(ids) else None

            if emb:
                records.append(EmbeddingRecord(
                    chunk_id=chunk_id or "",
                    document_id=document_id,
                    source_url=source_url,
                    text=text,
                    embedding=list(emb),
                    metadata=metadata or {},
                ))
            else:
                failed += 1
                errors.append(f"Missing embedding for chunk {i}")

        return EmbeddingResult(
            records=records,
            model=self._model,
            dimension=self._dimension,
            total_chunks=len(texts),
            failed_chunks=failed,
            errors=errors,
        )
