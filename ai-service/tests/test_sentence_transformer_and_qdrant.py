"""Focused sentence-transformer embedding and Qdrant vector store tests.

Tests use mocks/fakes only. No live Qdrant server or model download required.
"""
from __future__ import annotations

import json
import sys
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Sentence Transformer Embedding Tests
# ---------------------------------------------------------------------------


class TestSentenceTransformerProviderConstruction:
    """Test SentenceTransformerEmbeddingService construction."""

    def test_is_subclass_of_embedding_service(self):
        """SentenceTransformerEmbeddingService implements EmbeddingService ABC."""
        from app.services.embedding.base import EmbeddingService
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        assert issubclass(SentenceTransformerEmbeddingService, EmbeddingService)

    def test_default_model(self):
        """Default model is BAAI/bge-base-en-v1.5."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService()
        assert svc.get_model_name() == "BAAI/bge-base-en-v1.5"

    def test_custom_model(self):
        """Custom model name is respected."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(model="custom-model")
        assert svc.get_model_name() == "custom-model"

    def test_dimension_before_load(self):
        """get_dimension returns configured dimension before model load."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=512)
        assert svc.get_dimension() == 512

    def test_is_available_without_model_load(self):
        """is_available returns True when sentence-transformers is installed."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService()
        assert svc.is_available() is True

    def test_model_not_loaded_at_construction(self):
        """Model is not loaded during construction."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService()
        assert svc._model is None


class TestSentenceTransformerEmbedText:
    """Test embed_text behavior with mocked model."""

    def test_empty_text_returns_zero_vector(self):
        """Empty text returns a zero embedding vector."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        result = svc.embed_text(
            text="",
            document_id="doc-1",
            source_url="https://example.com",
            chunk_id="chunk-1",
        )
        assert result.embedding == [0.0] * 4
        assert result.chunk_id == "chunk-1"
        assert result.document_id == "doc-1"

    def test_whitespace_text_returns_zero_vector(self):
        """Whitespace-only text returns a zero embedding vector."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        result = svc.embed_text(text="   \n\t  ")
        assert result.embedding == [0.0] * 4

    def test_preserves_provenance(self):
        """embed_text preserves all provenance fields."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        # Mock the model to avoid download
        mock_model = MagicMock()
        mock_model.encode.return_value = [0.1, 0.2, 0.3, 0.4]
        svc._model = mock_model
        svc._actual_dimension = 4

        result = svc.embed_text(
            text="Test text",
            document_id="doc-123",
            source_url="https://example.com/spec.pdf",
            chunk_id="chunk-abc",
            metadata={"key": "value"},
        )
        assert result.document_id == "doc-123"
        assert result.source_url == "https://example.com/spec.pdf"
        assert result.chunk_id == "chunk-abc"
        assert result.text == "Test text"
        assert result.metadata == {"key": "value"}

    def test_deterministic_model_behavior(self):
        """Same input produces same output (via mocked model)."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        mock_model = MagicMock()
        mock_model.encode.return_value = [0.1, 0.2, 0.3, 0.4]
        svc._model = mock_model
        svc._actual_dimension = 4

        r1 = svc.embed_text(text="same input")
        r2 = svc.embed_text(text="same input")
        assert r1.embedding == r2.embedding


class TestSentenceTransformerEmbedTexts:
    """Test embed_texts batch behavior with mocked model."""

    def test_empty_list_returns_empty_result(self):
        """Empty list returns EmbeddingResult with zero records."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        result = svc.embed_texts([])
        assert result.total_chunks == 0
        assert result.records == []

    def test_batch_embedding(self):
        """Batch embedding produces correct number of records."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        mock_model = MagicMock()
        mock_model.encode.return_value = [
            [0.1, 0.2, 0.3, 0.4],
            [0.5, 0.6, 0.7, 0.8],
        ]
        svc._model = mock_model
        svc._actual_dimension = 4

        result = svc.embed_texts(
            texts=["text1", "text2"],
            document_id="doc-1",
            source_url="https://example.com",
            chunk_ids=["c1", "c2"],
        )
        assert result.total_chunks == 2
        assert result.failed_chunks == 0
        assert len(result.records) == 2
        assert result.records[0].chunk_id == "c1"
        assert result.records[1].chunk_id == "c2"

    def test_provenance_preserved_in_batch(self):
        """Batch embedding preserves provenance for all records."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        mock_model = MagicMock()
        mock_model.encode.return_value = [
            [0.1, 0.2, 0.3, 0.4],
            [0.5, 0.6, 0.7, 0.8],
        ]
        svc._model = mock_model
        svc._actual_dimension = 4

        result = svc.embed_texts(
            texts=["text1", "text2"],
            document_id="doc-1",
            source_url="https://example.com",
            metadata={"manufacturer": "Grundfos"},
        )
        for record in result.records:
            assert record.document_id == "doc-1"
            assert record.source_url == "https://example.com"
            assert record.metadata == {"manufacturer": "Grundfos"}


class TestSentenceTransformerFactory:
    """Test embedding factory selection for sentence_transformers."""

    def test_factory_returns_sentence_transformer_service(self):
        """EMBEDDING_PROVIDER=sentence_transformers returns SentenceTransformerEmbeddingService."""
        from app.services.embedding.config import get_embedding_service
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        env = {
            "EMBEDDING_PROVIDER": "sentence_transformers",
            "EMBEDDING_MODEL": "BAAI/bge-base-en-v1.5",
            "EMBEDDING_DIMENSION": "768",
        }
        with patch.dict("os.environ", env, clear=False):
            service = get_embedding_service()
            assert isinstance(service, SentenceTransformerEmbeddingService)

    def test_factory_preserves_in_memory(self):
        """in_memory provider still works."""
        from app.services.embedding.config import get_embedding_service
        from app.services.embedding.in_memory import InMemoryEmbeddingService

        with patch.dict("os.environ", {"EMBEDDING_PROVIDER": "in_memory"}, clear=False):
            service = get_embedding_service()
            assert isinstance(service, InMemoryEmbeddingService)

    def test_factory_preserves_ollama(self):
        """ollama provider still works."""
        from app.services.embedding.config import get_embedding_service
        from app.services.embedding.ollama_provider import OllamaEmbeddingService

        env = {
            "EMBEDDING_PROVIDER": "ollama",
            "EMBEDDING_API_KEY": "test-key",
        }
        with patch.dict("os.environ", env, clear=False):
            service = get_embedding_service()
            assert isinstance(service, OllamaEmbeddingService)

    def test_factory_unknown_provider_raises_error(self):
        """Unknown provider raises ValueError."""
        from app.services.embedding.config import get_embedding_service

        with patch.dict("os.environ", {"EMBEDDING_PROVIDER": "openai"}, clear=False):
            with pytest.raises(ValueError, match="Unknown EMBEDDING_PROVIDER"):
                get_embedding_service()

    def test_device_config_passed(self):
        """Device config is passed to the service."""
        from app.services.embedding.config import get_embedding_service
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        env = {
            "EMBEDDING_PROVIDER": "sentence_transformers",
            "EMBEDDING_MODEL": "test-model",
            "EMBEDDING_DIMENSION": "384",
            "EMBEDDING_DEVICE": "cpu",
        }
        with patch.dict("os.environ", env, clear=False):
            service = get_embedding_service()
            assert isinstance(service, SentenceTransformerEmbeddingService)
            assert service._device == "cpu"
            assert service._model_name == "test-model"

    def test_production_config_dimension_and_device(self):
        """Production embedding config passes model, 768 dimension, and cpu device."""
        from app.services.embedding.config import (
            get_embedding_config,
            get_embedding_service,
        )

        env = {
            "EMBEDDING_PROVIDER": "sentence_transformers",
            "EMBEDDING_MODEL": "BAAI/bge-base-en-v1.5",
            "EMBEDDING_DIMENSION": "768",
            "EMBEDDING_DEVICE": "cpu",
        }
        with patch.dict("os.environ", env, clear=False):
            config = get_embedding_config()
            assert config.provider == "sentence_transformers"
            assert config.model == "BAAI/bge-base-en-v1.5"
            assert config.dimension == 768
            assert config.device == "cpu"

            service = get_embedding_service()
            assert service.get_dimension() == 768
            assert service.get_model_name() == "BAAI/bge-base-en-v1.5"


class TestSentenceTransformerNoFakeEmbeddings:
    """Test that no fake embeddings are generated."""

    def test_no_sha256_in_provider(self):
        """SentenceTransformerEmbeddingService does not use SHA-256 for embeddings."""
        import inspect
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        source = inspect.getsource(SentenceTransformerEmbeddingService)
        assert "sha256" not in source.lower()
        assert "hashlib" not in source.lower()

    def test_no_numpy_random_in_provider(self):
        """Provider does not use random vector generation."""
        import inspect
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        source = inspect.getsource(SentenceTransformerEmbeddingService)
        assert "random" not in source.lower()
        assert "numpy.random" not in source.lower()


class TestSentenceTransformerJsonSerialization:
    """Test that embedding results are JSON-serializable."""

    def test_embed_text_result_is_json_safe(self):
        """EmbeddingRecord from embed_text is JSON-serializable."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        mock_model = MagicMock()
        mock_model.encode.return_value = [0.1, 0.2, 0.3, 0.4]
        svc._model = mock_model
        svc._actual_dimension = 4

        result = svc.embed_text(text="test")
        json_str = json.dumps(result.model_dump())
        assert "test" in json_str

    def test_embed_texts_result_is_json_safe(self):
        """EmbeddingResult from embed_texts is JSON-serializable."""
        from app.services.embedding.sentence_transformer_provider import (
            SentenceTransformerEmbeddingService,
        )

        svc = SentenceTransformerEmbeddingService(dimension=4)
        mock_model = MagicMock()
        mock_model.encode.return_value = [[0.1, 0.2, 0.3, 0.4]]
        svc._model = mock_model
        svc._actual_dimension = 4

        result = svc.embed_texts(texts=["test"])
        json_str = json.dumps(result.model_dump())
        assert "test" in json_str


# ---------------------------------------------------------------------------
# Qdrant Vector Store Tests
# ---------------------------------------------------------------------------


def _make_config(
    provider: str = "qdrant",
    url: str = "http://localhost:6333",
    collection: str = "test-chunks",
    dimension: int = 4,
    api_key: str | None = None,
    timeout: float = 10.0,
):
    """Create a valid VectorStoreConfig for testing."""
    from app.services.vector.config import VectorStoreConfig

    return VectorStoreConfig(
        provider=provider,
        url=url,
        api_key=api_key,
        collection=collection,
        dimension=dimension,
        timeout=timeout,
    )


def _make_record(
    chunk_id: str = "chunk-001",
    embedding: List[float] | None = None,
    document_id: str = "doc-001",
    source_url: str = "https://example.com/spec.pdf",
    text: str = "Grundfos CR15 A8 pump specification",
    page_number: int = 1,
    section: str = "Technical Data",
    chunk_index: int = 0,
    total_chunks: int = 5,
    metadata: Dict[str, Any] | None = None,
):
    """Create a VectorRecord for testing."""
    from app.services.vector.models import VectorRecord

    return VectorRecord(
        chunk_id=chunk_id,
        document_id=document_id,
        source_url=source_url,
        embedding=embedding or [0.1, 0.2, 0.3, 0.4],
        text=text,
        page_number=page_number,
        section=section,
        chunk_index=chunk_index,
        total_chunks=total_chunks,
        metadata=metadata or {},
    )


class TestQdrantConfigurationValidation:
    """Test QdrantVectorStore configuration validation."""

    def test_missing_url_raises_error(self):
        """Missing URL raises QdrantConfigurationError."""
        from app.services.vector.qdrant import QdrantVectorStore, QdrantConfigurationError

        config = _make_config(url="")
        with pytest.raises(QdrantConfigurationError, match="VECTOR_STORE_URL"):
            QdrantVectorStore(config)

    def test_missing_collection_raises_error(self):
        """Missing collection raises QdrantConfigurationError."""
        from app.services.vector.qdrant import QdrantVectorStore, QdrantConfigurationError

        config = _make_config(collection="")
        with pytest.raises(QdrantConfigurationError, match="VECTOR_STORE_COLLECTION"):
            QdrantVectorStore(config)

    def test_invalid_dimension_raises_error(self):
        """Dimension < 1 is rejected by Pydantic."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="greater than or equal to 1"):
            _make_config(dimension=0)

    def test_valid_config_creates_instance(self):
        """Valid configuration creates QdrantVectorStore."""
        from app.services.vector.qdrant import QdrantVectorStore

        config = _make_config()
        store = QdrantVectorStore(config)
        assert store is not None


class TestQdrantFactory:
    """Test vector store factory selection for qdrant."""

    def test_factory_returns_qdrant_store(self):
        """VECTOR_STORE_PROVIDER=qdrant returns QdrantVectorStore."""
        from app.services.vector.config import get_vector_store
        from app.services.vector.qdrant import QdrantVectorStore

        env = {
            "VECTOR_STORE_PROVIDER": "qdrant",
            "VECTOR_STORE_URL": "http://localhost:6333",
            "VECTOR_STORE_COLLECTION": "test",
            "VECTOR_STORE_DIMENSION": "128",
        }
        with patch.dict("os.environ", env, clear=False):
            store = get_vector_store()
            assert isinstance(store, QdrantVectorStore)

    def test_factory_production_qdrant_config(self):
        """Production Qdrant config passes URL, collection, and 768 dimension."""
        from app.services.vector.config import get_vector_store
        from app.services.vector.qdrant import QdrantVectorStore

        env = {
            "VECTOR_STORE_PROVIDER": "qdrant",
            "VECTOR_STORE_URL": "http://localhost:6333",
            "VECTOR_STORE_COLLECTION": "chunks",
            "VECTOR_STORE_DIMENSION": "768",
        }
        with patch.dict("os.environ", env, clear=False):
            store = get_vector_store()
            assert isinstance(store, QdrantVectorStore)
            assert store._config.url == "http://localhost:6333"
            assert store._config.collection == "chunks"
            assert store._config.dimension == 768

    def test_factory_preserves_in_memory(self):
        """in_memory provider still works."""
        from app.services.vector.config import get_vector_store
        from app.services.vector.in_memory import InMemoryVectorStore

        with patch.dict("os.environ", {"VECTOR_STORE_PROVIDER": "in_memory"}, clear=False):
            store = get_vector_store()
            assert isinstance(store, InMemoryVectorStore)

    def test_factory_preserves_pinecone(self):
        """pinecone provider still works."""
        from app.services.vector.config import get_vector_store
        from app.services.vector.pinecone import PineconeVectorStore

        env = {
            "VECTOR_STORE_PROVIDER": "pinecone",
            "VECTOR_STORE_API_KEY": "test-key",
            "VECTOR_STORE_URL": "https://test.svc.pinecone.io",
            "VECTOR_STORE_COLLECTION": "test",
            "VECTOR_STORE_DIMENSION": "128",
        }
        with patch.dict("os.environ", env, clear=False):
            store = get_vector_store()
            assert isinstance(store, PineconeVectorStore)


class TestQdrantUpsert:
    """Test Qdrant upsert behavior with mocked client."""

    def test_upsert_empty_returns_zero(self):
        """Upsert with empty list returns 0."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        assert store.upsert([]) == 0

    def test_upsert_preserves_provenance(self):
        """Upsert preserves all provenance fields in payload."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client

        record = _make_record(
            chunk_id="chunk-abc",
            document_id="doc-xyz",
            source_url="https://example.com/manual.pdf",
            text="Pump specification data",
            page_number=42,
            section="Flow Rate",
            chunk_index=7,
            total_chunks=10,
            metadata={"manufacturer": "Grundfos", "model": "CR15"},
        )
        store.upsert([record])

        # Verify upsert was called
        mock_client.upsert.assert_called_once()
        call_kwargs = mock_client.upsert.call_args
        points = call_kwargs.kwargs.get("points") or call_kwargs[1].get("points")
        payload = points[0].payload

        assert payload["chunk_id"] == "chunk-abc"
        assert payload["document_id"] == "doc-xyz"
        assert payload["source_url"] == "https://example.com/manual.pdf"
        assert payload["text"] == "Pump specification data"
        assert payload["page_number"] == 42
        assert payload["section"] == "Flow Rate"
        assert payload["chunk_index"] == 7
        assert payload["total_chunks"] == 10
        assert payload["manufacturer"] == "Grundfos"
        assert payload["model"] == "CR15"

    def test_upsert_uses_deterministic_uuid_for_point_id(self):
        """Upsert uses deterministic UUID5 derived from chunk_id as the Qdrant point ID."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client

        record = _make_record(chunk_id="deterministic-chunk-id")
        store.upsert([record])

        call_kwargs = mock_client.upsert.call_args
        points = call_kwargs.kwargs.get("points") or call_kwargs[1].get("points")
        # Point ID should be a valid UUID string
        import uuid
        point_id = points[0].id
        uuid_obj = uuid.UUID(point_id)
        # Same chunk_id should always produce the same UUID
        assert point_id == store._chunk_id_to_uuid("deterministic-chunk-id")

    def test_upsert_dimension_mismatch_raises_error(self):
        """Upsert with wrong embedding dimension raises QdrantConfigurationError."""
        from app.services.vector.qdrant import QdrantVectorStore, QdrantConfigurationError

        config = _make_config(dimension=4)
        store = QdrantVectorStore(config)
        mock_client = MagicMock()
        store._client = mock_client

        record = _make_record(embedding=[0.1, 0.2, 0.3])  # 3 != 4
        with pytest.raises(QdrantConfigurationError, match="dimension mismatch"):
            store.upsert([record])

    def test_upsert_connects_lazily(self):
        """Upsert triggers lazy connection on first call."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        assert store._client is None

        with patch.object(store, "_connect") as mock_connect:
            mock_client = MagicMock()
            store._client = mock_client
            store.upsert([_make_record()])
            mock_connect.assert_called()

    def test_upsert_creates_collection_when_missing(self):
        """Upsert auto-creates the collection (existing init mechanism)."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config(dimension=768, collection="chunks"))
        mock_client = MagicMock()
        mock_client.get_collection.side_effect = Exception("Collection does not exist")
        store._client = mock_client

        store.upsert([_make_record(embedding=[0.1] * 768)])

        mock_client.get_collection.assert_called_once_with("chunks")
        mock_client.create_collection.assert_called_once()
        call_kwargs = mock_client.create_collection.call_args
        vectors_config = call_kwargs.kwargs.get("vectors_config") or call_kwargs[1].get("vectors_config")
        assert vectors_config.size == 768
        assert vectors_config.distance.value == "Cosine"
        mock_client.upsert.assert_called_once()

    def test_upsert_reuses_existing_collection(self):
        """Upsert does not recreate an already-existing collection."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config(dimension=768, collection="chunks"))
        mock_client = MagicMock()
        store._client = mock_client

        store.upsert([_make_record(embedding=[0.1] * 768)])

        mock_client.get_collection.assert_called_once_with("chunks")
        mock_client.create_collection.assert_not_called()
        mock_client.upsert.assert_called_once()


class TestQdrantSearch:
    """Test Qdrant search behavior with mocked client."""

    def test_search_returns_results(self):
        """Search returns SearchResult list from Qdrant hits."""
        from app.services.vector.qdrant import QdrantVectorStore
        from unittest.mock import MagicMock

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client

        # Create mock search result
        mock_hit = MagicMock()
        mock_hit.id = "chunk-001"
        mock_hit.score = 0.95
        mock_hit.payload = {
            "chunk_id": "chunk-001",
            "document_id": "doc-001",
            "source_url": "https://example.com/spec.pdf",
            "text": "Pump data",
            "page_number": 1,
            "section": "Overview",
            "chunk_index": 0,
            "total_chunks": 3,
        }
        # query_points returns QueryResponse with .points attribute
        mock_response = MagicMock()
        mock_response.points = [mock_hit]
        mock_client.query_points.return_value = mock_response

        results = store.search(
            embedding=[0.1, 0.2, 0.3, 0.4],
            top_k=5,
        )

        assert len(results) == 1
        assert results[0].chunk_id == "chunk-001"
        assert results[0].score == 0.95
        assert results[0].document_id == "doc-001"

    def test_search_sorted_by_score_descending(self):
        """Search results are sorted by score descending."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client

        mock_hit_low = MagicMock()
        mock_hit_low.id = "c-low"
        mock_hit_low.score = 0.3
        mock_hit_low.payload = {"chunk_id": "c-low"}

        mock_hit_high = MagicMock()
        mock_hit_high.id = "c-high"
        mock_hit_high.score = 0.9
        mock_hit_high.payload = {"chunk_id": "c-high"}

        # query_points returns QueryResponse with .points attribute
        mock_response = MagicMock()
        mock_response.points = [mock_hit_low, mock_hit_high]
        mock_client.query_points.return_value = mock_response

        results = store.search(embedding=[0.1, 0.2, 0.3, 0.4], top_k=10)

        assert results[0].score == 0.9
        assert results[1].score == 0.3


class TestQdrantDelete:
    """Test Qdrant delete behavior with mocked client."""

    def test_delete_by_chunk_ids(self):
        """Delete with chunk_ids calls Qdrant delete with PointIdsList."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client

        count = store.delete(chunk_ids=["chunk-001", "chunk-002"])
        assert count == 2
        mock_client.delete.assert_called_once()

    def test_delete_no_filter_returns_zero(self):
        """Delete with no filter returns 0."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        count = store.delete()
        assert count == 0


class TestQdrantCount:
    """Test Qdrant count behavior with mocked client."""

    def test_count_no_filters_uses_collection_info(self):
        """Count without filters uses get_collection."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client

        mock_info = MagicMock()
        mock_info.points_count = 1234
        mock_client.get_collection.return_value = mock_info

        count = store.count()
        assert count == 1234


class TestQdrantClear:
    """Test Qdrant clear behavior with mocked client."""

    def test_clear_returns_count(self):
        """Clear returns the number of deleted records."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client

        mock_info = MagicMock()
        mock_info.points_count = 42
        mock_client.get_collection.return_value = mock_info

        result = store.clear()
        assert result == 42


class TestQdrantAvailability:
    """Test Qdrant is_available behavior."""

    def test_is_available_when_connected(self):
        """is_available returns True when connected."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client

        assert store.is_available() is True

    def test_is_available_returns_false_on_error(self):
        """is_available returns False when get_collections fails."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        mock_client = MagicMock()
        store._client = mock_client
        mock_client.get_collections.side_effect = Exception("Connection refused")

        assert store.is_available() is False


class TestQdrantCredentialSafety:
    """Test that credentials are not leaked."""

    def test_api_key_not_in_payload(self):
        """API key is never stored in vector payload."""
        from app.services.vector.qdrant import QdrantVectorStore

        config = _make_config(api_key="super-secret-key-12345")
        store = QdrantVectorStore(config)
        mock_client = MagicMock()
        store._client = mock_client

        store.upsert([_make_record()])

        call_kwargs = mock_client.upsert.call_args
        points = call_kwargs.kwargs.get("points") or call_kwargs[1].get("points")
        payload_str = str(points[0].payload)
        assert "super-secret-key" not in payload_str


class TestQdrantNoInfrastructureCreated:
    """Confirm that no Qdrant infrastructure is created automatically."""

    def test_no_client_in_constructor(self):
        """Constructor does NOT create a Qdrant client."""
        from app.services.vector.qdrant import QdrantVectorStore

        store = QdrantVectorStore(_make_config())
        assert store._client is None


class TestQdrantInterfaceCompliance:
    """Test that QdrantVectorStore implements VectorStore ABC."""

    def test_is_subclass(self):
        """QdrantVectorStore is a subclass of VectorStore."""
        from app.services.vector.qdrant import QdrantVectorStore
        from app.services.vector.base import VectorStore

        assert issubclass(QdrantVectorStore, VectorStore)

    def test_has_all_abstract_methods(self):
        """QdrantVectorStore implements all abstract methods."""
        from app.services.vector.qdrant import QdrantVectorStore

        required_methods = ["upsert", "search", "delete", "count", "is_available", "clear"]
        for method in required_methods:
            assert hasattr(QdrantVectorStore, method), f"Missing method: {method}"
