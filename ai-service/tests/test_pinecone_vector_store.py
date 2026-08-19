"""Focused Pinecone vector store provider tests.

Tests the PineconeVectorStore implementation using mocks/fakes only.
No real Pinecone calls are made — all external dependencies are mocked.
"""
from __future__ import annotations

import sys
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest

from app.services.vector.base import VectorStore
from app.services.vector.config import VectorStoreConfig, get_vector_store_config, get_vector_store
from app.services.vector.models import SearchResult, VectorRecord


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_config(
    provider: str = "pinecone",
    api_key: str = "test-api-key-12345",
    url: str = "https://test-index.svc.pinecone.io",
    collection: str = "test-chunks",
    dimension: int = 4,
    timeout: float = 10.0,
) -> VectorStoreConfig:
    """Create a valid VectorStoreConfig for testing."""
    return VectorStoreConfig(
        provider=provider,
        api_key=api_key,
        url=url,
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
) -> VectorRecord:
    """Create a VectorRecord for testing."""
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


# ---------------------------------------------------------------------------
# Configuration validation
# ---------------------------------------------------------------------------


class TestPineconeConfigurationValidation:
    """Test that PineconeVectorStore fails fast on invalid config."""

    def test_missing_api_key_raises_error(self):
        """Missing API key raises PineconeConfigurationError."""
        from app.services.vector.pinecone import PineconeVectorStore, PineconeConfigurationError

        config = _make_config(api_key="")
        with pytest.raises(PineconeConfigurationError, match="VECTOR_STORE_API_KEY"):
            PineconeVectorStore(config)

    def test_missing_url_raises_error(self):
        """Missing URL raises PineconeConfigurationError."""
        from app.services.vector.pinecone import PineconeVectorStore, PineconeConfigurationError

        config = _make_config(url="")
        with pytest.raises(PineconeConfigurationError, match="VECTOR_STORE_URL"):
            PineconeVectorStore(config)

    def test_missing_collection_raises_error(self):
        """Missing collection raises PineconeConfigurationError."""
        from app.services.vector.pinecone import PineconeVectorStore, PineconeConfigurationError

        config = _make_config(collection="")
        with pytest.raises(PineconeConfigurationError, match="VECTOR_STORE_COLLECTION"):
            PineconeVectorStore(config)

    def test_missing_dimension_raises_error(self):
        """Dimension < 1 is rejected by Pydantic before reaching PineconeVectorStore."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="greater than or equal to 1"):
            _make_config(dimension=0)

    def test_negative_dimension_raises_error(self):
        """Negative dimension is rejected by Pydantic before reaching PineconeVectorStore."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="greater than or equal to 1"):
            _make_config(dimension=-5)

    def test_valid_config_creates_instance(self):
        """Valid configuration creates PineconeVectorStore without error."""
        from app.services.vector.pinecone import PineconeVectorStore

        config = _make_config()
        store = PineconeVectorStore(config)
        assert store is not None


# ---------------------------------------------------------------------------
# Provider selection (factory)
# ---------------------------------------------------------------------------


class TestProviderFactory:
    """Test that get_vector_store() selects the correct provider."""

    def test_in_memory_provider_returns_in_memory(self):
        """VECTOR_STORE_PROVIDER=in_memory returns InMemoryVectorStore."""
        from app.services.vector.in_memory import InMemoryVectorStore

        with patch.dict("os.environ", {"VECTOR_STORE_PROVIDER": "in_memory"}):
            store = get_vector_store()
            assert isinstance(store, InMemoryVectorStore)

    def test_pinecone_provider_returns_pinecone(self):
        """VECTOR_STORE_PROVIDER=pinecone returns PineconeVectorStore."""
        from app.services.vector.pinecone import PineconeVectorStore

        env = {
            "VECTOR_STORE_PROVIDER": "pinecone",
            "VECTOR_STORE_API_KEY": "test-key",
            "VECTOR_STORE_URL": "https://test.svc.pinecone.io",
            "VECTOR_STORE_COLLECTION": "test-idx",
            "VECTOR_STORE_DIMENSION": "128",
        }
        with patch.dict("os.environ", env, clear=False):
            store = get_vector_store()
            assert isinstance(store, PineconeVectorStore)

    def test_unknown_provider_raises_error(self):
        """Unknown provider raises ValueError."""
        with patch.dict("os.environ", {"VECTOR_STORE_PROVIDER": "weaviate"}):
            with pytest.raises(ValueError, match="Unknown VECTOR_STORE_PROVIDER"):
                get_vector_store()

    def test_config_reads_env_vars(self):
        """get_vector_store_config reads from environment correctly."""
        env = {
            "VECTOR_STORE_PROVIDER": "pinecone",
            "VECTOR_STORE_API_KEY": "env-key",
            "VECTOR_STORE_URL": "https://env.svc.pinecone.io",
            "VECTOR_STORE_COLLECTION": "env-collection",
            "VECTOR_STORE_DIMENSION": "512",
            "VECTOR_STORE_TIMEOUT": "60.0",
        }
        with patch.dict("os.environ", env, clear=False):
            config = get_vector_store_config()
            assert config.provider == "pinecone"
            assert config.api_key == "env-key"
            assert config.url == "https://env.svc.pinecone.io"
            assert config.collection == "env-collection"
            assert config.dimension == 512
            assert config.timeout == 60.0

    def test_config_defaults_are_safe(self):
        """Default config uses in_memory with no credentials."""
        with patch.dict("os.environ", {}, clear=False):
            # Remove any existing VECTOR_STORE_* env vars
            for key in list(__import__("os").environ.keys()):
                if key.startswith("VECTOR_STORE_"):
                    del __import__("os").environ[key]
            config = get_vector_store_config()
            assert config.provider == "in_memory"
            assert config.api_key is None
            assert config.url is None


# ---------------------------------------------------------------------------
# Upsert contract
# ---------------------------------------------------------------------------


class TestPineconeUpsert:
    """Test Pinecone upsert behavior with mocked client."""

    def test_upsert_empty_returns_zero(self):
        """Upsert with empty list returns 0."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        assert store.upsert([]) == 0

    def test_upsert_single_batch(self):
        """Upsert with fewer than 100 records sends one batch."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        records = [_make_record(chunk_id=f"chunk-{i:03d}") for i in range(5)]
        result = store.upsert(records)

        assert result == 5
        mock_index.upsert.assert_called_once()
        call_kwargs = mock_index.upsert.call_args
        vectors = call_kwargs.kwargs.get("vectors") or call_kwargs[1].get("vectors")
        assert len(vectors) == 5

    def test_upsert_batches_at_100(self):
        """Upsert with >100 records sends multiple batches."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        records = [_make_record(chunk_id=f"chunk-{i:03d}") for i in range(250)]
        result = store.upsert(records)

        assert result == 250
        assert mock_index.upsert.call_count == 3  # 100 + 100 + 50

    def test_upsert_preserves_provenance(self):
        """Upsert preserves all provenance fields in metadata."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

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

        call_kwargs = mock_index.upsert.call_args
        vectors = call_kwargs.kwargs.get("vectors") or call_kwargs[1].get("vectors")
        meta = vectors[0]["metadata"]

        assert meta["chunk_id"] == "chunk-abc"
        assert meta["document_id"] == "doc-xyz"
        assert meta["source_url"] == "https://example.com/manual.pdf"
        assert meta["text"] == "Pump specification data"
        assert meta["page_number"] == 42
        assert meta["section"] == "Flow Rate"
        assert meta["chunk_index"] == 7
        assert meta["total_chunks"] == 10
        assert meta["manufacturer"] == "Grundfos"
        assert meta["model"] == "CR15"

    def test_upsert_uses_chunk_id_as_pinecone_id(self):
        """Upsert uses chunk_id as the Pinecone vector ID."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        record = _make_record(chunk_id="deterministic-chunk-id")
        store.upsert([record])

        call_kwargs = mock_index.upsert.call_args
        vectors = call_kwargs.kwargs.get("vectors") or call_kwargs[1].get("vectors")
        assert vectors[0]["id"] == "deterministic-chunk-id"

    def test_upsert_dimension_mismatch_raises_error(self):
        """Upsert with wrong embedding dimension raises PineconeConfigurationError."""
        from app.services.vector.pinecone import PineconeVectorStore, PineconeConfigurationError

        config = _make_config(dimension=4)
        store = PineconeVectorStore(config)
        mock_index = MagicMock()
        store._index = mock_index

        record = _make_record(embedding=[0.1, 0.2, 0.3])  # 3 != 4
        with pytest.raises(PineconeConfigurationError, match="dimension mismatch"):
            store.upsert([record])

    def test_upsert_connects_lazily(self):
        """Upsert triggers lazy connection on first call."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        assert store._index is None

        with patch.object(store, "_connect") as mock_connect:
            mock_index = MagicMock()
            store._index = mock_index
            store.upsert([_make_record()])
            mock_connect.assert_called()


# ---------------------------------------------------------------------------
# Search contract
# ---------------------------------------------------------------------------


class TestPineconeSearch:
    """Test Pinecone search behavior with mocked client."""

    def test_search_returns_results(self):
        """Search returns SearchResult list from Pinecone matches."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        mock_index.query.return_value = {
            "matches": [
                {
                    "id": "chunk-001",
                    "score": 0.95,
                    "metadata": {
                        "chunk_id": "chunk-001",
                        "document_id": "doc-001",
                        "source_url": "https://example.com/spec.pdf",
                        "text": "Pump data",
                        "page_number": 1,
                        "section": "Overview",
                        "chunk_index": 0,
                        "total_chunks": 3,
                    },
                },
                {
                    "id": "chunk-002",
                    "score": 0.87,
                    "metadata": {
                        "chunk_id": "chunk-002",
                        "document_id": "doc-001",
                        "source_url": "https://example.com/spec.pdf",
                        "text": "More data",
                        "page_number": 2,
                        "section": "Specs",
                        "chunk_index": 1,
                        "total_chunks": 3,
                    },
                },
            ]
        }

        results = store.search(
            embedding=[0.1, 0.2, 0.3, 0.4],
            top_k=5,
        )

        assert len(results) == 2
        assert results[0].chunk_id == "chunk-001"
        assert results[0].score == 0.95
        assert results[0].document_id == "doc-001"
        assert results[0].page_number == 1
        assert results[0].section == "Overview"

    def test_search_sorted_by_score_descending(self):
        """Search results are sorted by score descending."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        mock_index.query.return_value = {
            "matches": [
                {"id": "c-low", "score": 0.3, "metadata": {"chunk_id": "c-low"}},
                {"id": "c-high", "score": 0.9, "metadata": {"chunk_id": "c-high"}},
                {"id": "c-mid", "score": 0.6, "metadata": {"chunk_id": "c-mid"}},
            ]
        }

        results = store.search(embedding=[0.1, 0.2, 0.3, 0.4], top_k=10)

        assert results[0].score == 0.9
        assert results[1].score == 0.6
        assert results[2].score == 0.3

    def test_search_deterministic_tie_breaking(self):
        """Search results with same score are tie-broken by chunk_id."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        mock_index.query.return_value = {
            "matches": [
                {"id": "chunk-b", "score": 0.5, "metadata": {"chunk_id": "chunk-b"}},
                {"id": "chunk-a", "score": 0.5, "metadata": {"chunk_id": "chunk-a"}},
                {"id": "chunk-c", "score": 0.5, "metadata": {"chunk_id": "chunk-c"}},
            ]
        }

        results = store.search(embedding=[0.1, 0.2, 0.3, 0.4], top_k=10)

        assert results[0].chunk_id == "chunk-a"
        assert results[1].chunk_id == "chunk-b"
        assert results[2].chunk_id == "chunk-c"

    def test_search_passes_filters_to_pinecone(self):
        """Search passes metadata filters in Pinecone filter format."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.query.return_value = {"matches": []}

        store.search(
            embedding=[0.1, 0.2, 0.3, 0.4],
            top_k=5,
            filters={"document_id": "doc-001", "source_url": "https://example.com"},
        )

        call_kwargs = mock_index.query.call_args
        pinecone_filter = call_kwargs.kwargs.get("filter") or call_kwargs[1].get("filter")
        assert pinecone_filter is not None
        assert pinecone_filter["document_id"] == {"$eq": "doc-001"}
        assert pinecone_filter["source_url"] == {"$eq": "https://example.com"}

    def test_search_empty_results(self):
        """Search with no matches returns empty list."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.query.return_value = {"matches": []}

        results = store.search(embedding=[0.1, 0.2, 0.3, 0.4], top_k=5)
        assert results == []


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


class TestPineconeDelete:
    """Test Pinecone delete behavior with mocked client."""

    def test_delete_by_chunk_ids(self):
        """Delete with chunk_ids calls Pinecone delete with IDs."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        count = store.delete(chunk_ids=["chunk-001", "chunk-002"])
        assert count == 2
        mock_index.delete.assert_called_once_with(ids=["chunk-001", "chunk-002"])

    def test_delete_by_document_id(self):
        """Delete by document_id queries first, then deletes."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config(dimension=4))
        mock_index = MagicMock()
        store._index = mock_index

        mock_index.query.return_value = {
            "matches": [{"id": "c1"}, {"id": "c2"}, {"id": "c3"}]
        }

        count = store.delete(document_id="doc-001")
        assert count == 3
        mock_index.delete.assert_called_once_with(ids=["c1", "c2", "c3"])

    def test_delete_by_source_url(self):
        """Delete by source_url queries first, then deletes."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config(dimension=4))
        mock_index = MagicMock()
        store._index = mock_index

        mock_index.query.return_value = {
            "matches": [{"id": "c1"}, {"id": "c2"}]
        }

        count = store.delete(source_url="https://example.com/spec.pdf")
        assert count == 2

    def test_delete_no_filter_returns_zero(self):
        """Delete with no filter returns 0."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        count = store.delete()
        assert count == 0

    def test_delete_by_document_id_empty_returns_zero(self):
        """Delete by document_id with no matches returns 0."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config(dimension=4))
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.query.return_value = {"matches": []}

        count = store.delete(document_id="nonexistent")
        assert count == 0


# ---------------------------------------------------------------------------
# Count
# ---------------------------------------------------------------------------


class TestPineconeCount:
    """Test Pinecone count behavior with mocked client."""

    def test_count_no_filters_uses_stats(self):
        """Count without filters uses describe_index_stats."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.describe_index_stats.return_value = {"total_vector_count": 1234}

        count = store.count()
        assert count == 1234

    def test_count_with_document_id(self):
        """Count with document_id queries and counts matches."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config(dimension=4))
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.query.return_value = {
            "matches": [{"id": "c1"}, {"id": "c2"}]
        }

        count = store.count(document_id="doc-001")
        assert count == 2

    def test_count_with_source_url(self):
        """Count with source_url queries and counts matches."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config(dimension=4))
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.query.return_value = {
            "matches": [{"id": "c1"}]
        }

        count = store.count(source_url="https://example.com")
        assert count == 1


# ---------------------------------------------------------------------------
# Clear
# ---------------------------------------------------------------------------


class TestPineconeClear:
    """Test Pinecone clear behavior with mocked client."""

    def test_clear_calls_delete_all(self):
        """Clear calls delete with delete_all=True."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        result = store.clear()
        assert result == 1
        mock_index.delete.assert_called_once_with(delete_all=True)


# ---------------------------------------------------------------------------
# Availability
# ---------------------------------------------------------------------------


class TestPineconeAvailability:
    """Test Pinecone is_available behavior with mocked client."""

    def test_is_available_when_connected(self):
        """is_available returns True when connected and stats succeed."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        assert store.is_available() is True

    def test_is_available_returns_false_on_error(self):
        """is_available returns False when describe_index_stats fails."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.describe_index_stats.side_effect = Exception("Connection refused")

        assert store.is_available() is False

    def test_is_available_caches_failure(self):
        """is_available caches False after first failure."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.describe_index_stats.side_effect = Exception("fail")

        store.is_available()
        assert store._available is False
        # Second call should return False without calling describe_index_stats again
        assert store.is_available() is False
        assert mock_index.describe_index_stats.call_count == 1


# ---------------------------------------------------------------------------
# Credential safety
# ---------------------------------------------------------------------------


class TestPineconeCredentialSafety:
    """Test that credentials are not leaked in metadata/logs."""

    def test_api_key_not_in_metadata(self):
        """API key is never stored in vector metadata."""
        from app.services.vector.pinecone import PineconeVectorStore

        config = _make_config(api_key="super-secret-key-12345")
        store = PineconeVectorStore(config)
        mock_index = MagicMock()
        store._index = mock_index

        store.upsert([_make_record()])

        call_kwargs = mock_index.upsert.call_args
        vectors = call_kwargs.kwargs.get("vectors") or call_kwargs[1].get("vectors")
        metadata_str = str(vectors[0]["metadata"])
        assert "super-secret-key" not in metadata_str

    def test_api_key_not_in_search_results(self):
        """API key does not appear in search results."""
        from app.services.vector.pinecone import PineconeVectorStore

        config = _make_config(api_key="secret-12345")
        store = PineconeVectorStore(config)
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.query.return_value = {"matches": []}

        results = store.search(embedding=[0.1, 0.2, 0.3, 0.4], top_k=5)
        results_str = str(results)
        assert "secret-12345" not in results_str


# ---------------------------------------------------------------------------
# Raw content leakage
# ---------------------------------------------------------------------------


class TestPineconeRawContentSafety:
    """Test that raw document content is not stored unnecessarily."""

    def test_text_truncated_in_metadata(self):
        """Long text is truncated to max metadata value length."""
        from app.services.vector.pinecone import PineconeVectorStore, _MAX_METADATA_VALUE_LEN

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        long_text = "x" * 20000
        record = _make_record(text=long_text)
        store.upsert([record])

        call_kwargs = mock_index.upsert.call_args
        vectors = call_kwargs.kwargs.get("vectors") or call_kwargs[1].get("vectors")
        stored_text = vectors[0]["metadata"]["text"]
        assert len(stored_text) <= _MAX_METADATA_VALUE_LEN


# ---------------------------------------------------------------------------
# JSON-safe results
# ---------------------------------------------------------------------------


class TestPineconeJsonSafeResults:
    """Test that search results are JSON-serializable."""

    def test_search_results_are_json_safe(self):
        """Search results can be serialized to JSON."""
        import json

        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        mock_index.query.return_value = {
            "matches": [
                {
                    "id": "chunk-001",
                    "score": 0.95,
                    "metadata": {
                        "chunk_id": "chunk-001",
                        "document_id": "doc-001",
                        "source_url": "https://example.com",
                        "text": "Test content",
                        "page_number": 1,
                        "section": "Data",
                        "chunk_index": 0,
                        "total_chunks": 1,
                    },
                }
            ]
        }

        results = store.search(embedding=[0.1, 0.2, 0.3, 0.4], top_k=5)

        # Should serialize without error
        json_str = json.dumps([r.model_dump() for r in results])
        assert "chunk-001" in json_str

    def test_upsert_returns_int(self):
        """Upsert returns a plain int, not a complex object."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        result = store.upsert([_make_record()])
        assert isinstance(result, int)
        assert result == 1


# ---------------------------------------------------------------------------
# Deterministic request construction
# ---------------------------------------------------------------------------


class TestPineconeDeterministicConstruction:
    """Test that requests are constructed deterministically."""

    def test_upsert_deterministic_ids(self):
        """Same chunk_id always produces the same Pinecone ID."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index

        record = _make_record(chunk_id="deterministic-id-abc")
        store.upsert([record])

        call_kwargs = mock_index.upsert.call_args
        vectors = call_kwargs.kwargs.get("vectors") or call_kwargs[1].get("vectors")
        assert vectors[0]["id"] == "deterministic-id-abc"

    def test_search_deterministic_with_same_input(self):
        """Same embedding input produces the same request."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        mock_index = MagicMock()
        store._index = mock_index
        mock_index.query.return_value = {"matches": []}

        embedding = [0.1, 0.2, 0.3, 0.4]
        store.search(embedding=embedding, top_k=5)
        call1 = mock_index.query.call_args

        mock_index.query.return_value = {"matches": []}
        store.search(embedding=embedding, top_k=5)
        call2 = mock_index.query.call_args

        assert call1 == call2


# ---------------------------------------------------------------------------
# Interface compliance
# ---------------------------------------------------------------------------


class TestPineconeInterfaceCompliance:
    """Test that PineconeVectorStore implements VectorStore ABC."""

    def test_is_subclass(self):
        """PineconeVectorStore is a subclass of VectorStore."""
        from app.services.vector.pinecone import PineconeVectorStore

        assert issubclass(PineconeVectorStore, VectorStore)

    def test_has_all_abstract_methods(self):
        """PineconeVectorStore implements all abstract methods."""
        from app.services.vector.pinecone import PineconeVectorStore

        required_methods = ["upsert", "search", "delete", "count", "is_available", "clear"]
        for method in required_methods:
            assert hasattr(PineconeVectorStore, method), f"Missing method: {method}"

    def test_in_memory_also_compliant(self):
        """InMemoryVectorStore still passes interface compliance."""
        from app.services.vector.in_memory import InMemoryVectorStore

        assert issubclass(InMemoryVectorStore, VectorStore)
        store = InMemoryVectorStore()
        assert hasattr(store, "upsert")
        assert hasattr(store, "search")
        assert hasattr(store, "delete")
        assert hasattr(store, "count")
        assert hasattr(store, "is_available")
        assert hasattr(store, "clear")


# ---------------------------------------------------------------------------
# No Pinecone infrastructure created
# ---------------------------------------------------------------------------


class TestPineconeNoInfrastructureCreated:
    """Confirm that no Pinecone infrastructure is created automatically."""

    def test_no_index_creation_in_constructor(self):
        """Constructor does NOT create a Pinecone index."""
        from app.services.vector.pinecone import PineconeVectorStore

        store = PineconeVectorStore(_make_config())
        # Index is None until first operation
        assert store._index is None

    def test_no_pinecone_client_in_constructor(self):
        """Constructor does NOT import or instantiate Pinecone client."""
        from app.services.vector.pinecone import PineconeVectorStore
        import app.services.vector.pinecone as pinecone_mod

        # Store original _connect method
        original_connect = PineconeVectorStore._connect

        # Patch _connect to prevent any Pinecone operations
        with patch.object(PineconeVectorStore, "_connect"):
            store = PineconeVectorStore(_make_config())
            # Index should be None — no Pinecone client created
            assert store._index is None

    def test_connect_does_not_create_index(self):
        """_connect() connects to existing index, does NOT call create_index."""
        from app.services.vector.pinecone import PineconeVectorStore

        mock_pc = MagicMock()
        mock_pinecone_cls = MagicMock(return_value=mock_pc)

        with patch.dict("sys.modules", {"pinecone": MagicMock(Pinecone=mock_pinecone_cls)}):
            store = PineconeVectorStore(_make_config())
            store._connect()

            # Should call Index() to connect, NOT create_index()
            mock_pc.Index.assert_called_once_with("test-chunks")
            assert not mock_pc.create_index.called
