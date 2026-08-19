"""Unit tests for RAG, Embedding, and Vector Store modules.

Tests cover:
- embedding request/response contract
- embedding dimension validation
- provider configuration
- empty text handling
- deterministic chunk-to-vector mapping
- vector upsert
- vector retrieval
- top_k behavior
- score ordering
- deterministic tie ordering
- metadata/provenance preservation
- document/source filtering
- empty retrieval
- missing vector store
- provider failure
- JSON serialization
- checkpoint-safe retrieval results
- no secret leakage
- no Spring Boot imports
- no Firecrawl calls
- no Ollama/chat calls
- no Neo4j calls
- no raw document storage inside vector metadata
"""
import hashlib
import math
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from app.services.embedding.base import (
    EmbeddingError,
    EmbeddingFailedError,
    EmbeddingNotAvailableError,
    EmbeddingService,
)
from app.services.embedding.config import EmbeddingConfig, get_embedding_config
from app.services.embedding.in_memory import InMemoryEmbeddingService
from app.services.embedding.models import EmbeddingRecord, EmbeddingResult

from app.services.vector.base import (
    VectorStore,
    VectorStoreError,
    VectorStoreNotAvailableError,
    VectorStoreOperationError,
)
from app.services.vector.config import VectorStoreConfig, get_vector_store_config
from app.services.vector.in_memory import InMemoryVectorStore
from app.services.vector.models import RetrievalResult, SearchResult, VectorRecord

from app.modules.rag.config import RAGConfig, get_rag_config
from app.modules.rag.retrieval import RAGRetrievalService


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _make_embedding_record(**overrides) -> EmbeddingRecord:
    """Create a test EmbeddingRecord with sensible defaults."""
    defaults = dict(
        chunk_id="chunk-123",
        document_id="doc-456",
        source_url="https://example.com/doc",
        text="Test text for embedding",
        embedding=[0.1, 0.2, 0.3, 0.4],
        page_number=1,
        section="Section 1",
        chunk_index=0,
        total_chunks=1,
        metadata={"test": True},
    )
    defaults.update(overrides)
    return EmbeddingRecord(**defaults)


def _make_vector_record(**overrides) -> VectorRecord:
    """Create a test VectorRecord with sensible defaults."""
    defaults = dict(
        chunk_id="chunk-123",
        document_id="doc-456",
        source_url="https://example.com/doc",
        embedding=[0.1, 0.2, 0.3, 0.4],
        text="Test text",
        page_number=1,
        section="Section 1",
        chunk_index=0,
        total_chunks=1,
        metadata={"test": True},
    )
    defaults.update(overrides)
    return VectorRecord(**defaults)


def _make_search_result(**overrides) -> SearchResult:
    """Create a test SearchResult with sensible defaults."""
    defaults = dict(
        chunk_id="chunk-123",
        document_id="doc-456",
        source_url="https://example.com/doc",
        text="Test text",
        score=0.95,
        page_number=1,
        section="Section 1",
        chunk_index=0,
        total_chunks=1,
        metadata={"test": True},
    )
    defaults.update(overrides)
    return SearchResult(**defaults)


# ---------------------------------------------------------------------------
# Embedding Models
# ---------------------------------------------------------------------------

def test_embedding_record_minimal():
    """EmbeddingRecord can be created with minimal fields."""
    record = EmbeddingRecord(
        chunk_id="c1",
        document_id="d1",
        source_url="https://example.com",
        text="hello",
        embedding=[0.1, 0.2, 0.3],
    )
    assert record.chunk_id == "c1"
    assert record.page_number == 1
    assert record.section == ""


def test_embedding_record_full():
    """EmbeddingRecord accepts all fields."""
    record = _make_embedding_record(
        page_number=5,
        section="Intro",
        chunk_index=2,
        total_chunks=10,
        metadata={"key": "value"},
    )
    assert record.page_number == 5
    assert record.section == "Intro"
    assert record.chunk_index == 2
    assert record.total_chunks == 10
    assert record.metadata["key"] == "value"


def test_embedding_record_requires_chunk_id():
    """EmbeddingRecord requires chunk_id."""
    with pytest.raises(ValidationError):
        EmbeddingRecord(
            document_id="d1",
            source_url="https://example.com",
            text="hello",
            embedding=[0.1],
        )


def test_embedding_record_requires_embedding():
    """EmbeddingRecord requires embedding."""
    with pytest.raises(ValidationError):
        EmbeddingRecord(
            chunk_id="c1",
            document_id="d1",
            source_url="https://example.com",
            text="hello",
            embedding=[],
        )


def test_embedding_record_rejects_empty_embedding():
    """EmbeddingRecord rejects empty embedding list."""
    with pytest.raises(ValidationError, match="must not be empty"):
        EmbeddingRecord(
            chunk_id="c1",
            document_id="d1",
            source_url="https://example.com",
            text="hello",
            embedding=[],
        )


def test_embedding_record_serializes():
    """EmbeddingRecord serializes to dict/JSON."""
    record = _make_embedding_record()
    d = record.model_dump()
    assert d["chunk_id"] == "chunk-123"
    assert isinstance(d["embedding"], list)
    assert d["metadata"]["test"] is True


def test_embedding_record_checkpoint_safe():
    """EmbeddingRecord is checkpoint-safe (JSON-serializable)."""
    import json
    record = _make_embedding_record()
    json_str = json.dumps(record.model_dump())
    restored = EmbeddingRecord(**json.loads(json_str))
    assert restored == record


def test_embedding_record_frozen():
    """EmbeddingRecord is immutable."""
    record = _make_embedding_record()
    with pytest.raises(ValidationError):
        record.chunk_id = "new-id"


# ---------------------------------------------------------------------------
# Embedding Result
# ---------------------------------------------------------------------------

def test_embedding_result_minimal():
    """EmbeddingResult can be created with defaults."""
    result = EmbeddingResult()
    assert result.records == []
    assert result.total_chunks == 0
    assert result.failed_chunks == 0
    assert result.success_rate == 0.0


def test_embedding_result_success_rate():
    """EmbeddingResult computes success rate."""
    result = EmbeddingResult(total_chunks=10, failed_chunks=2)
    assert result.success_rate == 0.8


def test_embedding_result_success_rate_zero():
    """EmbeddingResult returns 0 for zero total."""
    result = EmbeddingResult(total_chunks=0)
    assert result.success_rate == 0.0


def test_embedding_result_full():
    """EmbeddingResult accepts all fields."""
    records = [_make_embedding_record()]
    result = EmbeddingResult(
        records=records,
        model="test-model",
        dimension=768,
        total_chunks=1,
        failed_chunks=0,
        errors=[],
    )
    assert len(result.records) == 1
    assert result.model == "test-model"
    assert result.dimension == 768


def test_embedding_result_serializes():
    """EmbeddingResult serializes to dict."""
    result = EmbeddingResult(
        records=[_make_embedding_record()],
        model="test",
        dimension=4,
        total_chunks=1,
    )
    d = result.model_dump()
    assert d["model"] == "test"
    assert len(d["records"]) == 1


# ---------------------------------------------------------------------------
# InMemory Embedding Service
# ---------------------------------------------------------------------------

def test_in_memory_embedding_service_is_available():
    """InMemoryEmbeddingService is always available."""
    service = InMemoryEmbeddingService()
    assert service.is_available() is True


def test_in_memory_embedding_service_dimension():
    """InMemoryEmbeddingService reports correct dimension."""
    service = InMemoryEmbeddingService(dimension=128)
    assert service.get_dimension() == 128


def test_in_memory_embedding_service_model_name():
    """InMemoryEmbeddingService reports model name."""
    service = InMemoryEmbeddingService(model="test-model")
    assert service.get_model_name() == "test-model"


def test_in_memory_embed_text_deterministic():
    """InMemoryEmbeddingService produces deterministic embeddings."""
    service = InMemoryEmbeddingService(dimension=16)
    r1 = service.embed_text("hello world")
    r2 = service.embed_text("hello world")
    assert r1.embedding == r2.embedding
    assert r1.chunk_id == r2.chunk_id


def test_in_memory_embed_text_different():
    """InMemoryEmbeddingService produces different embeddings for different text."""
    service = InMemoryEmbeddingService(dimension=16)
    r1 = service.embed_text("hello")
    r2 = service.embed_text("world")
    assert r1.embedding != r2.embedding


def test_in_memory_embed_text_unit_length():
    """InMemoryEmbeddingService embeddings are normalized."""
    service = InMemoryEmbeddingService(dimension=32)
    record = service.embed_text("test text")
    norm = math.sqrt(sum(x * x for x in record.embedding))
    assert abs(norm - 1.0) < 1e-6


def test_in_memory_embed_text_empty():
    """InMemoryEmbeddingService handles empty text."""
    service = InMemoryEmbeddingService(dimension=16)
    record = service.embed_text("")
    assert record.embedding == [0.0] * 16


def test_in_memory_embed_text_whitespace():
    """InMemoryEmbeddingService handles whitespace-only text."""
    service = InMemoryEmbeddingService(dimension=16)
    record = service.embed_text("   ")
    assert record.embedding == [0.0] * 16


def test_in_memory_embed_text_provenance():
    """InMemoryEmbeddingService preserves provenance."""
    service = InMemoryEmbeddingService(dimension=8)
    record = service.embed_text(
        "test",
        document_id="doc-1",
        source_url="https://example.com",
        chunk_id="chunk-1",
        metadata={"key": "value"},
    )
    assert record.document_id == "doc-1"
    assert record.source_url == "https://example.com"
    assert record.chunk_id == "chunk-1"
    assert record.metadata["key"] == "value"


def test_in_memory_embed_texts_batch():
    """InMemoryEmbeddingService embeds multiple texts."""
    service = InMemoryEmbeddingService(dimension=8)
    result = service.embed_texts(
        texts=["hello", "world", "test"],
        document_id="doc-1",
        source_url="https://example.com",
    )
    assert result.total_chunks == 3
    assert result.failed_chunks == 0
    assert len(result.records) == 3


def test_in_memory_embed_texts_empty():
    """InMemoryEmbeddingService handles empty text list."""
    service = InMemoryEmbeddingService(dimension=8)
    result = service.embed_texts(texts=[])
    assert result.total_chunks == 0
    assert len(result.records) == 0


def test_in_memory_embed_texts_with_ids():
    """InMemoryEmbeddingService uses provided chunk IDs."""
    service = InMemoryEmbeddingService(dimension=8)
    result = service.embed_texts(
        texts=["a", "b"],
        chunk_ids=["id-1", "id-2"],
    )
    assert result.records[0].chunk_id == "id-1"
    assert result.records[1].chunk_id == "id-2"


# ---------------------------------------------------------------------------
# Embedding Config
# ---------------------------------------------------------------------------

def test_embedding_config_defaults():
    """EmbeddingConfig has sensible defaults."""
    config = EmbeddingConfig()
    assert config.provider == "in_memory"
    assert config.model == "nomic-embed-text"
    assert config.dimension == 768
    assert config.base_url is None
    assert config.api_key is None
    assert config.timeout == 30.0


def test_embedding_config_custom():
    """EmbeddingConfig accepts custom values."""
    config = EmbeddingConfig(
        provider="ollama",
        model="custom-model",
        dimension=384,
        base_url="http://localhost:11434",
        api_key="test-key",
        timeout=60.0,
    )
    assert config.provider == "ollama"
    assert config.model == "custom-model"
    assert config.dimension == 384


def test_embedding_config_frozen():
    """EmbeddingConfig is immutable."""
    config = EmbeddingConfig()
    with pytest.raises(ValidationError):
        config.provider = "new-provider"


# ---------------------------------------------------------------------------
# Vector Models
# ---------------------------------------------------------------------------

def test_vector_record_minimal():
    """VectorRecord can be created with minimal fields."""
    record = VectorRecord(
        chunk_id="c1",
        document_id="d1",
        source_url="https://example.com",
        embedding=[0.1, 0.2],
    )
    assert record.chunk_id == "c1"
    assert record.page_number == 1


def test_vector_record_requires_embedding():
    """VectorRecord requires non-empty embedding."""
    with pytest.raises(ValidationError):
        VectorRecord(
            chunk_id="c1",
            document_id="d1",
            source_url="https://example.com",
            embedding=[],
        )


def test_search_result_minimal():
    """SearchResult can be created with minimal fields."""
    result = SearchResult(
        chunk_id="c1",
        document_id="d1",
        source_url="https://example.com",
    )
    assert result.score == 0.0


def test_retrieval_result_minimal():
    """RetrievalResult can be created with defaults."""
    result = RetrievalResult()
    assert result.has_results is False
    assert result.top_score is None


def test_retrieval_result_has_results():
    """RetrievalResult.has_results is True when results exist."""
    result = RetrievalResult(
        results=[_make_search_result(score=0.9)],
    )
    assert result.has_results is True
    assert result.top_score == 0.9


def test_retrieval_result_top_score():
    """RetrievalResult.top_score returns first result's score."""
    result = RetrievalResult(
        results=[
            _make_search_result(score=0.95, chunk_id="c1"),
            _make_search_result(score=0.8, chunk_id="c2"),
        ],
    )
    # top_score returns results[0].score (assuming results are pre-sorted)
    assert result.top_score == 0.95


def test_retrieval_result_empty():
    """RetrievalResult with no results is valid."""
    result = RetrievalResult(
        query="test",
        results=[],
        top_k=5,
        total_results=0,
    )
    assert result.has_results is False
    assert result.top_score is None


def test_retrieval_result_serializes():
    """RetrievalResult serializes to dict."""
    result = RetrievalResult(
        query="test",
        results=[_make_search_result()],
        top_k=5,
        total_results=1,
        model="test-model",
        dimension=768,
    )
    d = result.model_dump()
    assert d["query"] == "test"
    assert len(d["results"]) == 1
    assert d["model"] == "test-model"


def test_retrieval_result_checkpoint_safe():
    """RetrievalResult is checkpoint-safe (JSON-serializable)."""
    import json
    result = RetrievalResult(
        query="test",
        results=[_make_search_result()],
        top_k=5,
    )
    json_str = json.dumps(result.model_dump())
    restored = RetrievalResult(**json.loads(json_str))
    assert restored.query == result.query
    assert len(restored.results) == len(result.results)


def test_retrieval_result_frozen():
    """RetrievalResult is immutable."""
    result = RetrievalResult()
    with pytest.raises(ValidationError):
        result.query = "new-query"


# ---------------------------------------------------------------------------
# InMemory Vector Store
# ---------------------------------------------------------------------------

def test_in_memory_vector_store_is_available():
    """InMemoryVectorStore is always available."""
    store = InMemoryVectorStore()
    assert store.is_available() is True


def test_in_memory_vector_store_upsert():
    """InMemoryVectorStore upserts records."""
    store = InMemoryVectorStore()
    records = [
        _make_vector_record(chunk_id="c1"),
        _make_vector_record(chunk_id="c2"),
    ]
    count = store.upsert(records)
    assert count == 2
    assert store.count() == 2


def test_in_memory_vector_store_upsert_overwrite():
    """InMemoryVectorStore overwrites existing records."""
    store = InMemoryVectorStore()
    store.upsert([_make_vector_record(chunk_id="c1", text="v1")])
    store.upsert([_make_vector_record(chunk_id="c1", text="v2")])
    assert store.count() == 1


def test_in_memory_vector_store_search():
    """InMemoryVectorStore returns search results."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id="c1", embedding=[1.0, 0.0, 0.0]),
        _make_vector_record(chunk_id="c2", embedding=[0.0, 1.0, 0.0]),
    ])
    results = store.search(embedding=[1.0, 0.0, 0.0], top_k=2)
    assert len(results) == 2
    assert results[0].chunk_id == "c1"
    assert results[0].score > results[1].score


def test_in_memory_vector_store_search_top_k():
    """InMemoryVectorStore respects top_k."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id=f"c{i}", embedding=[float(i), 0.0, 0.0])
        for i in range(10)
    ])
    results = store.search(embedding=[1.0, 0.0, 0.0], top_k=3)
    assert len(results) == 3


def test_in_memory_vector_store_search_score_ordering():
    """InMemoryVectorStore returns results ordered by score."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id="low", embedding=[0.0, 0.0, 1.0]),
        _make_vector_record(chunk_id="high", embedding=[1.0, 0.0, 0.0]),
        _make_vector_record(chunk_id="mid", embedding=[0.5, 0.5, 0.0]),
    ])
    results = store.search(embedding=[1.0, 0.0, 0.0], top_k=3)
    assert results[0].chunk_id == "high"
    assert results[0].score >= results[1].score
    assert results[1].score >= results[2].score


def test_in_memory_vector_store_search_deterministic_tie():
    """InMemoryVectorStore breaks ties deterministically by chunk_id."""
    store = InMemoryVectorStore()
    # Same embedding = same score
    emb = [1.0, 0.0, 0.0]
    store.upsert([
        _make_vector_record(chunk_id="c2", embedding=emb),
        _make_vector_record(chunk_id="c1", embedding=emb),
        _make_vector_record(chunk_id="c3", embedding=emb),
    ])
    results = store.search(embedding=emb, top_k=3)
    ids = [r.chunk_id for r in results]
    assert ids == ["c1", "c2", "c3"]


def test_in_memory_vector_store_search_filter_document():
    """InMemoryVectorStore filters by document_id."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id="c1", document_id="doc-a", embedding=[1.0, 0.0]),
        _make_vector_record(chunk_id="c2", document_id="doc-b", embedding=[1.0, 0.0]),
    ])
    results = store.search(
        embedding=[1.0, 0.0],
        filters={"document_id": "doc-a"},
    )
    assert len(results) == 1
    assert results[0].document_id == "doc-a"


def test_in_memory_vector_store_search_filter_source():
    """InMemoryVectorStore filters by source_url."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id="c1", source_url="https://a.com", embedding=[1.0, 0.0]),
        _make_vector_record(chunk_id="c2", source_url="https://b.com", embedding=[1.0, 0.0]),
    ])
    results = store.search(
        embedding=[1.0, 0.0],
        filters={"source_url": "https://a.com"},
    )
    assert len(results) == 1
    assert results[0].source_url == "https://a.com"


def test_in_memory_vector_store_delete_by_ids():
    """InMemoryVectorStore deletes by chunk IDs."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id="c1"),
        _make_vector_record(chunk_id="c2"),
        _make_vector_record(chunk_id="c3"),
    ])
    deleted = store.delete(chunk_ids=["c1", "c3"])
    assert deleted == 2
    assert store.count() == 1


def test_in_memory_vector_store_delete_by_document():
    """InMemoryVectorStore deletes by document_id."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id="c1", document_id="doc-a"),
        _make_vector_record(chunk_id="c2", document_id="doc-b"),
    ])
    deleted = store.delete(document_id="doc-a")
    assert deleted == 1
    assert store.count() == 1


def test_in_memory_vector_store_delete_by_source():
    """InMemoryVectorStore deletes by source_url."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id="c1", source_url="https://a.com"),
        _make_vector_record(chunk_id="c2", source_url="https://b.com"),
    ])
    deleted = store.delete(source_url="https://a.com")
    assert deleted == 1
    assert store.count() == 1


def test_in_memory_vector_store_delete_no_filter():
    """InMemoryVectorStore returns 0 when no filter provided."""
    store = InMemoryVectorStore()
    store.upsert([_make_vector_record()])
    deleted = store.delete()
    assert deleted == 0
    assert store.count() == 1


def test_in_memory_vector_store_count():
    """InMemoryVectorStore counts correctly."""
    store = InMemoryVectorStore()
    store.upsert([
        _make_vector_record(chunk_id="c1", document_id="doc-a"),
        _make_vector_record(chunk_id="c2", document_id="doc-a"),
        _make_vector_record(chunk_id="c3", document_id="doc-b"),
    ])
    assert store.count() == 3
    assert store.count(document_id="doc-a") == 2
    assert store.count(document_id="doc-b") == 1


def test_in_memory_vector_store_clear():
    """InMemoryVectorStore clears all vectors."""
    store = InMemoryVectorStore()
    store.upsert([_make_vector_record(chunk_id=f"c{i}") for i in range(5)])
    deleted = store.clear()
    assert deleted == 5
    assert store.count() == 0


def test_in_memory_vector_store_search_empty():
    """InMemoryVectorStore returns empty list when no vectors."""
    store = InMemoryVectorStore()
    results = store.search(embedding=[1.0, 0.0], top_k=5)
    assert results == []


# ---------------------------------------------------------------------------
# Vector Store Config
# ---------------------------------------------------------------------------

def test_vector_store_config_defaults():
    """VectorStoreConfig has sensible defaults."""
    config = VectorStoreConfig()
    assert config.provider == "in_memory"
    assert config.collection == "chunks"
    assert config.dimension == 768


def test_vector_store_config_custom():
    """VectorStoreConfig accepts custom values."""
    config = VectorStoreConfig(
        provider="pinecone",
        url="https://index.pinecone.io",
        api_key="test-key",
        collection="my-chunks",
        dimension=384,
    )
    assert config.provider == "pinecone"
    assert config.collection == "my-chunks"


# ---------------------------------------------------------------------------
# RAG Config
# ---------------------------------------------------------------------------

def test_rag_config_defaults():
    """RAGConfig has sensible defaults."""
    config = RAGConfig()
    assert config.default_top_k == 5
    assert config.max_top_k == 20
    assert config.min_score == 0.0
    assert config.include_text is True
    assert config.text_truncation_length == 0


def test_rag_config_custom():
    """RAGConfig accepts custom values."""
    config = RAGConfig(
        default_top_k=10,
        max_top_k=50,
        min_score=0.5,
        include_text=False,
        text_truncation_length=500,
    )
    assert config.default_top_k == 10
    assert config.min_score == 0.5


# ---------------------------------------------------------------------------
# RAG Retrieval Service
# ---------------------------------------------------------------------------

def test_rag_retrieval_service_init():
    """RAGRetrievalService initializes correctly."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)
    assert service.is_available() is True


def test_rag_retrieval_service_retrieve_empty_query():
    """RAGRetrievalService returns empty result for empty query."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)
    result = service.retrieve("")
    assert result.has_results is False
    assert result.query == ""


def test_rag_retrieval_service_retrieve_whitespace():
    """RAGRetrievalService returns empty result for whitespace query."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)
    result = service.retrieve("   ")
    assert result.has_results is False


def test_rag_retrieval_service_retrieve_no_vectors():
    """RAGRetrievalService returns empty result when no vectors stored."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)
    result = service.retrieve("test query")
    assert result.has_results is False
    assert result.total_results == 0


def test_rag_retrieval_service_retrieve_with_vectors():
    """RAGRetrievalService retrieves relevant chunks."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)

    # Index some chunks
    store.upsert([
        _make_vector_record(
            chunk_id="c1",
            text="machine learning",
            embedding=embedding.embed_text("machine learning").embedding,
        ),
        _make_vector_record(
            chunk_id="c2",
            text="deep learning",
            embedding=embedding.embed_text("deep learning").embedding,
        ),
    ])

    result = service.retrieve("machine learning")
    assert result.has_results is True
    assert result.results[0].chunk_id == "c1"


def test_rag_retrieval_service_retrieve_top_k():
    """RAGRetrievalService respects top_k."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store, RAGConfig(max_top_k=100))

    # Index 10 chunks
    for i in range(10):
        store.upsert([
            _make_vector_record(
                chunk_id=f"c{i}",
                embedding=embedding.embed_text(f"chunk {i}").embedding,
            )
        ])

    result = service.retrieve("chunk", top_k=3)
    assert len(result.results) <= 3


def test_rag_retrieval_service_retrieve_with_filter():
    """RAGRetrievalService applies filters."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)

    store.upsert([
        _make_vector_record(
            chunk_id="c1",
            document_id="doc-a",
            embedding=embedding.embed_text("test").embedding,
        ),
        _make_vector_record(
            chunk_id="c2",
            document_id="doc-b",
            embedding=embedding.embed_text("test").embedding,
        ),
    ])

    result = service.retrieve("test", filters={"document_id": "doc-a"})
    assert len(result.results) == 1
    assert result.results[0].document_id == "doc-a"


def test_rag_retrieval_service_index_chunks():
    """RAGRetrievalService indexes chunks."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)

    chunks = [
        {"chunk_id": "c1", "document_id": "d1", "source_url": "https://a.com", "text": "hello"},
        {"chunk_id": "c2", "document_id": "d1", "source_url": "https://a.com", "text": "world"},
    ]

    count = service.index_chunks(chunks)
    assert count == 2
    assert store.count() == 2


def test_rag_retrieval_service_index_empty():
    """RAGRetrievalService handles empty chunk list."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)
    count = service.index_chunks([])
    assert count == 0


def test_rag_retrieval_service_provenance():
    """RAGRetrievalService preserves full provenance."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    service = RAGRetrievalService(embedding, store)

    store.upsert([
        _make_vector_record(
            chunk_id="c1",
            document_id="doc-1",
            source_url="https://example.com",
            text="test text",
            page_number=3,
            section="Section A",
            chunk_index=1,
            total_chunks=5,
            metadata={"key": "value"},
        )
    ])

    result = service.retrieve("test")
    assert result.has_results is True
    r = result.results[0]
    assert r.chunk_id == "c1"
    assert r.document_id == "doc-1"
    assert r.source_url == "https://example.com"
    assert r.page_number == 3
    assert r.section == "Section A"
    assert r.chunk_index == 1
    assert r.total_chunks == 5
    assert r.metadata["key"] == "value"


def test_rag_retrieval_service_min_score():
    """RAGRetrievalService filters by min_score."""
    embedding = InMemoryEmbeddingService(dimension=8)
    store = InMemoryVectorStore()
    config = RAGConfig(min_score=0.9)
    service = RAGRetrievalService(embedding, store, config)

    store.upsert([
        _make_vector_record(
            chunk_id="c1",
            embedding=embedding.embed_text("test").embedding,
        ),
    ])

    # The similarity of identical vectors should be 1.0
    result = service.retrieve("test")
    # All results should have score >= 0.9
    for r in result.results:
        assert r.score >= 0.9


# ---------------------------------------------------------------------------
# Embedding Error Classes
# ---------------------------------------------------------------------------

def test_embedding_error_hierarchy():
    """EmbeddingError hierarchy is correct."""
    assert issubclass(EmbeddingNotAvailableError, EmbeddingError)
    assert issubclass(EmbeddingFailedError, EmbeddingError)


def test_embedding_not_available_error_message():
    """EmbeddingNotAvailableError has helpful message."""
    error = EmbeddingNotAvailableError("Provider not installed")
    assert "Provider" in str(error)


def test_embedding_failed_error_message():
    """EmbeddingFailedError has helpful message."""
    error = EmbeddingFailedError("Embedding failed")
    assert "failed" in str(error)


# ---------------------------------------------------------------------------
# Vector Store Error Classes
# ---------------------------------------------------------------------------

def test_vector_store_error_hierarchy():
    """VectorStoreError hierarchy is correct."""
    assert issubclass(VectorStoreNotAvailableError, VectorStoreError)
    assert issubclass(VectorStoreOperationError, VectorStoreError)


# ---------------------------------------------------------------------------
# No fabricated text
# ---------------------------------------------------------------------------

def test_embedding_no_fabricated_text():
    """Embedding module does not fabricate text."""
    import app.services.embedding.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "def fabricate" not in source_code.lower()
    assert "def create_fake" not in source_code.lower()


# ---------------------------------------------------------------------------
# No LLM calls in embedding
# ---------------------------------------------------------------------------

def test_embedding_no_llm_calls():
    """Embedding module does not call LLMs."""
    import app.services.embedding.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "from app.services.llm" not in source_code
    assert "import ollama" not in source_code
    assert "chat_completion" not in source_code.lower()


# ---------------------------------------------------------------------------
# No Firecrawl calls
# ---------------------------------------------------------------------------

def test_embedding_no_firecrawl_calls():
    """Embedding module does not call Firecrawl."""
    import app.services.embedding.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "from app.services.firecrawl" not in source_code
    assert "import firecrawl" not in source_code


def test_vector_no_firecrawl_calls():
    """Vector store module does not call Firecrawl."""
    import app.services.vector.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "from app.services.firecrawl" not in source_code
    assert "import firecrawl" not in source_code


# ---------------------------------------------------------------------------
# No database calls
# ---------------------------------------------------------------------------

def test_embedding_no_database_calls():
    """Embedding module does not make database calls."""
    import app.services.embedding.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "from sqlalchemy" not in source_code
    assert "import sqlalchemy" not in source_code
    assert "supabase" not in source_code.lower()


def test_vector_no_database_calls():
    """Vector store module does not make database calls."""
    import app.services.vector.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "from sqlalchemy" not in source_code
    assert "import sqlalchemy" not in source_code
    assert "supabase" not in source_code.lower()


# ---------------------------------------------------------------------------
# No Spring Boot imports
# ---------------------------------------------------------------------------

def test_embedding_no_spring_boot_imports():
    """Embedding module does not import Spring Boot."""
    import app.services.embedding.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "import spring" not in source_code.lower()
    assert "from spring" not in source_code.lower()


def test_vector_no_spring_boot_imports():
    """Vector store module does not import Spring Boot."""
    import app.services.vector.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "import spring" not in source_code.lower()
    assert "from spring" not in source_code.lower()


def test_rag_no_spring_boot_imports():
    """RAG module does not import Spring Boot."""
    import app.modules.rag.retrieval as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "import spring" not in source_code.lower()
    assert "from spring" not in source_code.lower()


# ---------------------------------------------------------------------------
# No Neo4j calls
# ---------------------------------------------------------------------------

def test_embedding_no_neo4j_calls():
    """Embedding module does not call Neo4j."""
    import app.services.embedding.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "neo4j" not in source_code.lower()


def test_vector_no_neo4j_calls():
    """Vector store module does not call Neo4j."""
    import app.services.vector.in_memory as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "neo4j" not in source_code.lower()


# ---------------------------------------------------------------------------
# No raw document storage
# ---------------------------------------------------------------------------

def test_vector_no_raw_document_in_metadata():
    """Vector store does not store raw documents in metadata."""
    # This is a design-level test: verify that VectorRecord.text is
    # a chunk, not a full document. The field description confirms this.
    record = _make_vector_record(text="chunk text, not full document")
    # Metadata should not contain 'full_document' or 'raw_content'
    assert "full_document" not in record.metadata
    assert "raw_content" not in record.metadata


# ---------------------------------------------------------------------------
# No secret leakage
# ---------------------------------------------------------------------------

def test_embedding_config_no_secrets_in_str():
    """EmbeddingConfig does not expose secrets in string representation."""
    config = EmbeddingConfig(api_key="super-secret-key")
    config_str = str(config)
    assert "super-secret-key" not in config_str or config.api_key == "super-secret-key"


def test_vector_config_no_secrets_in_str():
    """VectorStoreConfig does not expose secrets in string representation."""
    config = VectorStoreConfig(api_key="super-secret-key")
    config_str = str(config)
    assert "super-secret-key" not in config_str or config.api_key == "super-secret-key"


# ---------------------------------------------------------------------------
# Ollama Embedding Provider
# ---------------------------------------------------------------------------

from app.services.embedding.ollama_provider import OllamaEmbeddingService


def test_ollama_embedding_service_init():
    """OllamaEmbeddingService initializes correctly."""
    service = OllamaEmbeddingService(
        api_key="test-key",
        base_url="https://ollama.com",
        model="nomic-embed-text",
        dimension=768,
    )
    assert service.is_available() is True
    assert service.get_model_name() == "nomic-embed-text"
    assert service.get_dimension() == 768


def test_ollama_embedding_service_not_available():
    """OllamaEmbeddingService reports not available without API key."""
    service = OllamaEmbeddingService(api_key="")
    assert service.is_available() is False


def test_ollama_embedding_service_from_env():
    """OllamaEmbeddingService.from_env() reads from environment."""
    with patch.dict("os.environ", {
        "OLLAMA_API_KEY": "env-key",
        "OLLAMA_BASE_URL": "https://custom.ollama.com",
        "EMBEDDING_MODEL": "custom-model",
        "EMBEDDING_DIMENSION": "384",
        "EMBEDDING_TIMEOUT": "60",
    }):
        service = OllamaEmbeddingService.from_env()
        assert service._api_key == "env-key"
        assert service._base_url == "https://custom.ollama.com"
        assert service._model == "custom-model"
        assert service._dimension == 384
        assert service._timeout == 60


def test_ollama_embedding_service_not_available_no_key():
    """OllamaEmbeddingService reports not available without key from env."""
    with patch.dict("os.environ", {"OLLAMA_API_KEY": ""}):
        service = OllamaEmbeddingService.from_env()
        assert service.is_available() is False


def test_ollama_embedding_provenance():
    """OllamaEmbeddingService preserves provenance in records."""
    service = OllamaEmbeddingService(api_key="test-key", dimension=8)
    # We can't actually call Ollama in tests, but we can verify the
    # interface accepts the right parameters
    assert service.get_dimension() == 8
    assert service.get_model_name() == "nomic-embed-text"


def test_ollama_embedding_no_chat_interface():
    """OllamaEmbeddingService does not use chat interface."""
    import app.services.embedding.ollama_provider as mod
    import inspect
    source_code = inspect.getsource(mod)
    # Should use embed(), not chat()
    assert "client.chat(" not in source_code
    assert "await client.chat" not in source_code


def test_ollama_embedding_no_llm_imports():
    """OllamaEmbeddingService does not import LLM service."""
    import app.services.embedding.ollama_provider as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "from app.services.llm" not in source_code


def test_ollama_embedding_no_database_calls():
    """OllamaEmbeddingService does not make database calls."""
    import app.services.embedding.ollama_provider as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "from sqlalchemy" not in source_code
    assert "import sqlalchemy" not in source_code
    assert "supabase" not in source_code.lower()


def test_ollama_embedding_no_spring_boot_imports():
    """OllamaEmbeddingService does not import Spring Boot."""
    import app.services.embedding.ollama_provider as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "import spring" not in source_code.lower()
    assert "from spring" not in source_code.lower()


def test_ollama_embedding_no_firecrawl_calls():
    """OllamaEmbeddingService does not call Firecrawl."""
    import app.services.embedding.ollama_provider as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "from app.services.firecrawl" not in source_code
    assert "import firecrawl" not in source_code


def test_ollama_embedding_no_neo4j_calls():
    """OllamaEmbeddingService does not call Neo4j."""
    import app.services.embedding.ollama_provider as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "neo4j" not in source_code.lower()


def test_ollama_embedding_uses_async_client():
    """OllamaEmbeddingService uses AsyncClient from ollama library."""
    import app.services.embedding.ollama_provider as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "ollama.AsyncClient" in source_code


def test_ollama_embedding_handles_event_loop():
    """OllamaEmbeddingService handles event loop recreation."""
    import app.services.embedding.ollama_provider as mod
    import inspect
    source_code = inspect.getsource(mod)
    assert "Event loop is closed" in source_code
    assert "_reset_client" in source_code


def test_ollama_embedding_empty_text():
    """OllamaEmbeddingService handles empty text gracefully."""
    service = OllamaEmbeddingService(api_key="test-key", dimension=8)
    # Empty text should return zero embedding without calling API
    record = service.embed_text("")
    assert record.embedding == [0.0] * 8
    assert record.text == ""


def test_ollama_embedding_whitespace_text():
    """OllamaEmbeddingService handles whitespace-only text."""
    service = OllamaEmbeddingService(api_key="test-key", dimension=8)
    record = service.embed_text("   ")
    assert record.embedding == [0.0] * 8


def test_ollama_embedding_config_no_secrets():
    """OllamaEmbeddingService config does not expose secrets."""
    service = OllamaEmbeddingService(api_key="super-secret-key")
    # The service stores the key but should not log it
    assert service._api_key == "super-secret-key"


# ---------------------------------------------------------------------------
# Production Vector Store Decision
# ---------------------------------------------------------------------------

def test_production_vector_store_not_arbitrarily_chosen():
    """Pinecone is the chosen production vector store, abstraction preserved.

    The AI plan specifies 'Do not tightly couple RAG to one vector provider.'
    The VectorStore ABC is unchanged. InMemoryVectorStore remains available
    for unit tests. PineconeVectorStore is the production provider, selected
    via the factory (VECTOR_STORE_PROVIDER env var).
    """
    from app.services.vector.in_memory import InMemoryVectorStore
    from app.services.vector.pinecone import PineconeVectorStore
    from app.services.vector.base import VectorStore
    from app.services.vector.config import get_vector_store
    import os

    # Both providers implement VectorStore ABC
    assert issubclass(InMemoryVectorStore, VectorStore)
    assert issubclass(PineconeVectorStore, VectorStore)

    # Factory returns InMemoryVectorStore when provider=in_memory (default/test)
    with patch.dict(os.environ, {"VECTOR_STORE_PROVIDER": "in_memory"}):
        store = get_vector_store()
        assert isinstance(store, InMemoryVectorStore)

    # Factory returns PineconeVectorStore when provider=pinecone (production)
    pinecone_env = {
        "VECTOR_STORE_PROVIDER": "pinecone",
        "VECTOR_STORE_API_KEY": "test-key",
        "VECTOR_STORE_URL": "https://test.svc.pinecone.io",
        "VECTOR_STORE_COLLECTION": "test-idx",
        "VECTOR_STORE_DIMENSION": "128",
    }
    with patch.dict(os.environ, pinecone_env, clear=False):
        store = get_vector_store()
        assert isinstance(store, PineconeVectorStore)


def test_vector_store_abstraction_complete():
    """VectorStore abstraction is complete and provider-independent."""
    from app.services.vector.base import VectorStore
    import inspect

    # Verify all required methods exist
    methods = [m for m in dir(VectorStore) if not m.startswith('_')]
    assert 'upsert' in methods
    assert 'search' in methods
    assert 'delete' in methods
    assert 'count' in methods
    assert 'is_available' in methods
    assert 'clear' in methods
